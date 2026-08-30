"""
Algorithms for the three questions in the machine test.

Design note on "optimize solutions where applicable":

Every function below loads the *whole* route tree with a single
``select_related`` query and then works on plain Python dictionaries.  The
alternative - following ``route.parent`` / ``route.airport`` through the ORM -
issues one query per hop, which is the classic N+1 problem.  With one query up
front, each traversal is O(V + E) in memory and O(1) in database round-trips.
"""

import heapq
from collections import defaultdict

from django.utils.html import escape

from .models import Airport, AirportRoute, Position


# --------------------------------------------------------------------------
# Tree loading
# --------------------------------------------------------------------------


class RouteTree:
    """
    An in-memory snapshot of the airport tree, built from one database query.

    Attributes
    ----------
    airports : dict[int, Airport]
        Every airport, keyed by primary key.
    children : dict[int, dict[str, tuple[int, int]]]
        ``children[parent_pk]["LEFT"] == (child_pk, duration)``.
    parents : dict[int, tuple[int, int]]
        ``parents[child_pk] == (parent_pk, duration)`` - the edge upwards.
    """

    def __init__(self):
        # One query for the edges, and one for airports that have no edges at
        # all (a freshly added root), so isolated nodes are still visible.
        routes = AirportRoute.objects.select_related("parent", "airport")

        self.airports = {}
        self.children = defaultdict(dict)
        self.parents = {}

        for route in routes:
            self.airports[route.parent_id] = route.parent
            self.airports[route.airport_id] = route.airport
            self.children[route.parent_id][route.position] = (
                route.airport_id,
                route.duration,
            )
            self.parents[route.airport_id] = (route.parent_id, route.duration)

        for airport in Airport.objects.all():
            self.airports.setdefault(airport.pk, airport)

    # -- helpers ----------------------------------------------------------

    def roots(self):
        """Airports with no parent. A well-formed tree has exactly one."""
        return [
            airport
            for pk, airport in self.airports.items()
            if pk not in self.parents
        ]

    def child(self, airport_pk, position):
        """Return ``(child_airport, duration)`` on the given side, or ``None``."""
        edge = self.children.get(airport_pk, {}).get(position)
        if edge is None:
            return None
        child_pk, duration = edge
        return self.airports[child_pk], duration

    def subtree_pks(self, airport_pk):
        """
        Every airport pk in the subtree rooted at ``airport_pk`` (itself included).

        Used to remove an airport cleanly: deleting only the airport itself
        would leave its children without a parent, breaking the "always one
        connected tree" guarantee, so removal takes the whole branch below it.
        """
        pks = [airport_pk]
        queue = [airport_pk]
        while queue:
            current = queue.pop()
            for edge in self.children.get(current, {}).values():
                child_pk, _duration = edge
                pks.append(child_pk)
                queue.append(child_pk)
        return pks


# --------------------------------------------------------------------------
# Question 1 - Find the Nth Left or Right Node in an Airport Route
# --------------------------------------------------------------------------


def nth_node(airport, position, n, tree=None):
    """
    Walk ``n`` steps down the ``position`` (LEFT/RIGHT) branch from ``airport``.

    Starting at the selected airport we repeatedly take the left (or right)
    child.  The 1st left node of A is A's left child, the 2nd left node is that
    child's own left child, and so on - which is what the diagram in the
    specification describes.

    Returns
    -------
    dict | None
        ``{"airport", "total_duration", "path"}`` where ``path`` is the list of
        ``(airport, duration_from_previous)`` hops taken, or ``None`` when the
        branch ends before the Nth step.  Runs in O(n).
    """
    tree = tree or RouteTree()

    current = airport
    total_duration = 0
    path = [(airport, None)]

    for _ in range(n):
        step = tree.child(current.pk, position)
        if step is None:
            # The branch ran out before we reached the Nth node.
            return None
        current, duration = step
        total_duration += duration
        path.append((current, duration))

    return {"airport": current, "total_duration": total_duration, "path": path}


# --------------------------------------------------------------------------
# Question 2 - Find the Longest Node based on duration in the Airport
# --------------------------------------------------------------------------


def longest_node(tree=None, start=None):
    """
    Find the airport whose total duration from ``start`` is the largest.

    This is the "longest path" through the tree measured in minutes rather than
    in number of hops.  Implemented as an *iterative* depth-first search - a
    recursive version would risk a ``RecursionError`` on a deep, unbalanced
    tree, and the machine test asks for optimised solutions.

    Parameters
    ----------
    start : Airport, optional
        Search only the subtree below this airport, instead of the whole
        network from its actual root - lets this question be explored from
        any point, the same way Q1 and Q3 already take a chosen airport.

    Returns
    -------
    dict | None
        ``{"airport", "total_duration", "path"}`` for the furthest airport, or
        ``None`` when there is nothing to search. Runs in O(V).
    """
    tree = tree or RouteTree()
    starts = [start] if start is not None else tree.roots()
    if not starts:
        return None

    best = None
    # Stack entries: (airport_pk, total_duration_so_far, path_of_pks)
    stack = [(s.pk, 0, [s.pk]) for s in starts]

    while stack:
        airport_pk, total, path = stack.pop()

        if best is None or total > best["total_duration"]:
            best = {
                "airport": tree.airports[airport_pk],
                "total_duration": total,
                "path": [tree.airports[pk] for pk in path],
            }

        for child_pk, duration in tree.children.get(airport_pk, {}).values():
            stack.append((child_pk, total + duration, path + [child_pk]))

    return best


def longest_route_edge():
    """The single longest direct connection - shown alongside the longest path."""
    return (
        AirportRoute.objects.select_related("parent", "airport")
        .order_by("-duration", "airport__code")
        .first()
    )


# --------------------------------------------------------------------------
# Question 3 - Find the Shortest Node based on duration Between Two Airports
# --------------------------------------------------------------------------


def shortest_path(source, destination, tree=None):
    """
    Shortest total duration between two airports, travelling either direction
    along the route edges.

    In a strict tree there is exactly one path between any two nodes, so the
    "shortest" path is that unique path (up to the lowest common ancestor and
    back down).  Dijkstra is used anyway because it stays correct if the data
    ever contains more than one root or an extra connection, and it costs only
    O(E log V) - negligible here while removing a whole class of edge cases.

    Returns
    -------
    dict | None
        ``{"total_duration", "path", "steps", "hops"}`` - ``path`` is the list
        of airports from source to destination; ``steps`` pairs each airport
        with its duration from the previous stop (``None`` for the first),
        the shape templates iterate over; ``hops`` is just the raw duration
        list. ``None`` if unreachable.
    """
    tree = tree or RouteTree()

    if source.pk == destination.pk:
        return {"total_duration": 0, "path": [source], "steps": [(source, None)], "hops": []}

    # Build an undirected adjacency list: a flight can be taken either way.
    adjacency = defaultdict(list)
    for parent_pk, edges in tree.children.items():
        for child_pk, duration in edges.values():
            adjacency[parent_pk].append((child_pk, duration))
            adjacency[child_pk].append((parent_pk, duration))

    distances = {source.pk: 0}
    previous = {}
    visited = set()
    queue = [(0, source.pk)]

    while queue:
        current_distance, current_pk = heapq.heappop(queue)

        # Stale heap entry - a shorter route to this node was already settled.
        if current_pk in visited:
            continue
        visited.add(current_pk)

        if current_pk == destination.pk:
            return _rebuild_path(tree, previous, source.pk, destination.pk, current_distance)

        for neighbour_pk, duration in adjacency[current_pk]:
            candidate = current_distance + duration
            if candidate < distances.get(neighbour_pk, float("inf")):
                distances[neighbour_pk] = candidate
                previous[neighbour_pk] = (current_pk, duration)
                heapq.heappush(queue, (candidate, neighbour_pk))

    return None


def _rebuild_path(tree, previous, source_pk, destination_pk, total_duration):
    """Walk the ``previous`` map backwards to turn Dijkstra's result into a path."""
    pks = [destination_pk]
    hops = []
    node = destination_pk

    while node != source_pk:
        node, duration = previous[node]
        pks.append(node)
        hops.append(duration)

    pks.reverse()
    hops.reverse()
    path = [tree.airports[pk] for pk in pks]
    return {
        "total_duration": total_duration,
        "path": path,
        # (airport, duration-from-previous-stop) pairs - convenient for templates,
        # matching the shape nth_node() already returns.
        "steps": list(zip(path, [None] + hops)),
        "hops": hops,
    }


# --------------------------------------------------------------------------
# Presentation helper
# --------------------------------------------------------------------------


# Grid spacing for the tree diagram, in SVG user units (== pixels here).
#
# A parent's two duration badges sit at the midpoint of each edge, and in the
# tightest case (two adjacent leaf children) those midpoints end up exactly
# _SPACING_X / 2 apart - so that has to clear the badge's own width
# (_LABEL_W) with room to spare, or the two badges overlap regardless of how
# many airports are in the tree.
_NODE_W, _NODE_H = 64, 40
_LABEL_W = 60
_SPACING_X, _SPACING_Y = 190, 110
_MARGIN = 50


def render_tree_diagram(tree=None):
    """
    Render the route network as an actual SVG tree diagram: a box per
    airport, a line per connection, laid out the same way as the
    specification's own diagram (root at top, branches going down-left and
    down-right).

    Coordinates are computed here in Python rather than left to CSS, so the
    layout is exact and doesn't depend on browser quirks: every leaf airport
    gets its own column (left to right, in tree order), and every parent is
    centred above the average position of its children - the standard
    approach for drawing a binary tree.
    """
    tree = tree or RouteTree()
    roots = tree.roots()
    if not roots:
        return '<p class="empty-tree">No airports yet. Add the root airport below to begin.</p>'

    # -- 1. Assign each airport a (column, depth) grid position ----------
    positions = {}
    next_column = [0]

    def place(airport_pk, depth):
        edges = tree.children.get(airport_pk, {})
        left = edges.get(Position.LEFT)
        right = edges.get(Position.RIGHT)
        child_columns = []
        if left:
            child_columns.append(place(left[0], depth + 1))
        if right:
            child_columns.append(place(right[0], depth + 1))
        if child_columns:
            column = sum(child_columns) / len(child_columns)
        else:
            column = next_column[0]
            next_column[0] += 1
        positions[airport_pk] = (column, depth)
        return column

    for root in roots:
        place(root.pk, 0)
        next_column[0] += 1  # leave a gap if the data ever has more than one root

    max_column = max(column for column, _ in positions.values())
    max_depth = max(depth for _, depth in positions.values())

    def pixel(airport_pk):
        column, depth = positions[airport_pk]
        return _MARGIN + column * _SPACING_X, _MARGIN + depth * _SPACING_Y

    width = _MARGIN * 2 + max_column * _SPACING_X + _NODE_W
    height = _MARGIN * 2 + max_depth * _SPACING_Y + _NODE_H

    # -- 2. Draw a line + duration label for every connection ------------
    root_pks = {root.pk for root in roots}
    svg_parts = []
    for parent_pk in positions:
        for position in (Position.LEFT, Position.RIGHT):
            edge = tree.children.get(parent_pk, {}).get(position)
            if not edge:
                continue
            child_pk, duration = edge
            px, py = pixel(parent_pk)
            cx, cy = pixel(child_pk)
            mid_x, mid_y = (px + cx) / 2, (py + cy) / 2
            svg_parts.append(
                f'<line x1="{px}" y1="{py}" x2="{cx}" y2="{cy}" '
                'stroke="#c3cde0" stroke-width="2" />'
            )
            svg_parts.append(
                f'<rect x="{mid_x - _LABEL_W / 2}" y="{mid_y - 12}" '
                f'width="{_LABEL_W}" height="22" rx="6" fill="#eef3ff" stroke="#c3cde0" />'
            )
            svg_parts.append(
                f'<text x="{mid_x}" y="{mid_y + 4}" text-anchor="middle" font-size="11" '
                'font-family="ui-monospace,Consolas,monospace" fill="#2457d6">'
                f"{Position(position).label[0]} &#183; {duration}m</text>"
            )

    # -- 3. Draw a box + code label for every airport ---------------------
    for airport_pk in positions:
        airport = tree.airports[airport_pk]
        px, py = pixel(airport_pk)
        is_root = airport_pk in root_pks
        border = "#2457d6" if is_root else "#94a3b8"
        svg_parts.append(
            f'<rect x="{px - _NODE_W / 2}" y="{py - _NODE_H / 2}" '
            f'width="{_NODE_W}" height="{_NODE_H}" rx="10" '
            f'fill="#ffffff" stroke="{border}" stroke-width="2" />'
        )
        svg_parts.append(
            f'<text x="{px}" y="{py + 5}" text-anchor="middle" font-size="15" '
            'font-weight="700" font-family="ui-monospace,Consolas,monospace" '
            f'fill="#172033">{escape(airport.code)}</text>'
        )
        if is_root:
            svg_parts.append(
                f'<text x="{px}" y="{py - _NODE_H / 2 - 8}" text-anchor="middle" '
                'font-size="10" font-weight="600" fill="#2457d6">ROOT</text>'
            )

    svg = (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        'xmlns="http://www.w3.org/2000/svg" role="img" '
        'aria-label="Airport route tree diagram">' + "".join(svg_parts) + "</svg>"
    )
    return f'<div class="tree-diagram">{svg}</div>'


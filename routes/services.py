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


def longest_node(tree=None):
    """
    Find the airport whose total duration from the root is the largest.

    This is the "longest path" through the tree measured in minutes rather than
    in number of hops.  Implemented as an *iterative* depth-first search - a
    recursive version would risk a ``RecursionError`` on a deep, unbalanced
    tree, and the machine test asks for optimised solutions.

    Returns
    -------
    dict | None
        ``{"airport", "total_duration", "path"}`` for the furthest airport, or
        ``None`` when the tree is empty.  Runs in O(V).
    """
    tree = tree or RouteTree()
    roots = tree.roots()
    if not roots:
        return None

    best = None
    # Stack entries: (airport_pk, total_duration_so_far, path_of_pks)
    stack = [(root.pk, 0, [root.pk]) for root in roots]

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
        ``{"total_duration", "path", "hops"}`` where ``path`` is the list of
        airports from source to destination, or ``None`` if unreachable.
    """
    tree = tree or RouteTree()

    if source.pk == destination.pk:
        return {"total_duration": 0, "path": [source], "hops": []}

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
    return {
        "total_duration": total_duration,
        "path": [tree.airports[pk] for pk in pks],
        "hops": hops,
    }


# --------------------------------------------------------------------------
# Presentation helper
# --------------------------------------------------------------------------


def tree_outline(tree=None):
    """
    Render the tree as indented rows for the template, e.g.::

        A
          left  150 min  B
          right 250 min  C

    Returns a list of ``{"depth", "label", "airport", "duration"}`` dicts.
    """
    tree = tree or RouteTree()
    rows = []

    # Iterative pre-order walk so left is always listed above right.
    stack = [(root.pk, 0, None, None) for root in reversed(tree.roots())]
    while stack:
        airport_pk, depth, label, duration = stack.pop()
        rows.append(
            {
                "depth": depth,
                "label": label,
                "airport": tree.airports[airport_pk],
                "duration": duration,
            }
        )
        edges = tree.children.get(airport_pk, {})
        for position in (Position.RIGHT, Position.LEFT):  # reversed: stack pops LIFO
            edge = edges.get(position)
            if edge:
                child_pk, child_duration = edge
                stack.append(
                    (child_pk, depth + 1, Position(position).label, child_duration)
                )

    return rows

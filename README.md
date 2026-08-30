# Flight Routes System — Django Machine Test

Airports are modelled as a **binary route tree**, matching the diagram in the
specification: each airport can have a `left` and a `right` connection, and every
connection carries a duration.

```
        Airport A
     left/      \right
   150            250
     /              \
Airport B        Airport C
```

## Requirements

Python 3.10+ (developed on 3.13). No JavaScript build step, no external
services — everything runs from `manage.py` with the packages in
`requirements.txt` (Django only).

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # loads the exact A/B/C tree from the diagram above
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

Run the tests with `python manage.py test` (22 tests covering all three
questions, the add-route form's validation, and the remove-airport action).

## Project structure

```
routes/
  models.py                    Airport, AirportRoute - the binary tree
  forms.py                     every form (add route, Q1/Q2/Q3 search, remove)
  services.py                  the three algorithms + the SVG diagram renderer
  views.py                     dashboard() and analysis() - the only two pages
  tests.py                     22 tests
  management/commands/
    seed_demo.py                loads the A/B/C demo data
templates/routes/
  base.html                    shared page shell (styles, header, nav)
  dashboard.html                add-route form, Q1 search, route diagram
  analysis.html                 Q2 and Q3 search + results
  _icon_*.html, _hop_icon.html  small inline-SVG icon partials
```

## Where each requirement is answered

| Requirement | Location |
| --- | --- |
| Django models | [routes/models.py](routes/models.py) |
| Form to add an Airport Route (airport code, position, duration) | `AirportRouteForm` in [routes/forms.py](routes/forms.py) |
| Q1 — Nth left or right node (+ search form) | `nth_node()` in [routes/services.py](routes/services.py), `NodeSearchForm`, dashboard page |
| Q2 — Longest node based on duration (+ search form) | `longest_node()` in [routes/services.py](routes/services.py), `LongestPathForm`, analysis page |
| Q3 — Shortest node between two airports | `shortest_path()` in [routes/services.py](routes/services.py), analysis page |

Two extras beyond the spec, added while testing the app rather than requested
by it - both explained under [Demo walkthrough](#demo-walkthrough) below:

| Extra | Location |
| --- | --- |
| Route network diagram (SVG, redraws on every change) | `render_tree_diagram()` in [routes/services.py](routes/services.py) |
| Remove an airport (+ everything below it) | `RemoveAirportForm` in [routes/forms.py](routes/forms.py), dashboard page |

## Demo walkthrough

After `seed_demo`, the tree has exactly the three airports from the specification
diagram: `A` (root), `A → B` left at 150 min, `A → C` right at 250 min.

1. **Q1** — Dashboard → starting airport `A`, direction `Left`, N = `1`
   → **B**, 150 min. N = `2` correctly reports that the branch ends there.
2. **Q2** — Analysis page → **C**, 250 min from the root (`A → C`), since 250 > 150.
3. **Q3** — Analysis page → From `B`, To `C`
   → **400 min**, `B → A → C` (2 hops) — the path goes up to the common
   airport `A` and back down, which is the case that makes a real shortest-path
   search necessary instead of just picking a direct edge.

To see multi-level behaviour (N > 1, a path through several intermediate
airports), add a couple more routes from the dashboard — e.g. attach a `D`
under `B`, then search `A`, Left, N = `2`.

Question 2's "From" defaults to the root but can be pointed at any airport to
search only the subtree below it; its optional "To" isn't part of the
algorithm (there's nothing to search for once both ends are fixed - it just
looks the duration up), but is offered so the form has the same shape as
Question 3.

An airport can be removed (with everything connected below it) from the
"Remove an airport" toggle at the bottom of the dashboard, for undoing
test data without touching the database directly.

Data can also be managed at `/admin/` after `python manage.py createsuperuser`.

## Design decisions

**Model.** `Airport` holds only the code. `AirportRoute` is the *edge*:
`parent → airport` at a `position` (LEFT/RIGHT) for a `duration` in minutes.
Keeping the edge in its own table puts the duration with the connection it
describes, and maps one-to-one onto the form the specification asks for.

The tree shape is enforced in the database, not just in Python:

- `unique(parent, position)` — a parent has at most one left and one right child.
- `OneToOneField` on `airport` — an airport has at most one parent.
- a check constraint stopping an airport connecting to itself.

**Form.** The specification lists *airport code, position and duration*. A parent
airport field is also needed, since "left, 150 min" is meaningless without saying
what it is left *of*. Leaving the parent blank creates the root, which is how the
first airport is added. The airport code is free text — typing a new code creates
the airport, so a whole tree can be built from one form.

**Optimisation.** Every algorithm loads the tree with a single `select_related`
query into `RouteTree`, then works in memory:

- `nth_node` — O(n) walk down one branch.
- `longest_node` — O(V) *iterative* DFS. Iterative rather than recursive so a
  deep, unbalanced tree cannot cause a `RecursionError`.
- `shortest_path` — Dijkstra over the edges treated as undirected, O(E log V).
  A tree has exactly one path between any two nodes, so Dijkstra is not strictly
  required; it is used because it stays correct if the data ever ends up with a
  second root or an extra connection, at negligible cost.

The alternative — following `route.parent` through the ORM on each hop — issues
one query per step (the N+1 problem). Both views build the snapshot once and
share it across questions.

## Assumptions

The specification left some points open, and the company could not be reached for
clarification, so the following were assumed:

1. **"Position" means left or right**, per the diagram — not an ordinal index.
2. **"Nth left node"** means walking N steps down the left branch (the 1st left
   node of A is A's left child, the 2nd is that child's left child, and so on).
3. **"Longest node based on duration"** means the airport with the greatest total
   duration from the root, measured in minutes rather than in number of hops. The
   longest single connection is displayed alongside it, since that is the other
   reasonable reading.
4. **"Shortest between two airports"** means the full path, including any
   intermediate airports, travelling connections in either direction.
5. Durations are whole minutes; the diagram's "km" labels are treated as the same
   edge weight either way.

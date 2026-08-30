# Flight Routes System — Django Machine Test

Airports are modelled as a **binary route tree**, matching the diagram in the
specification: each airport can have a `left` and a `right` connection, and every
connection carries a duration.

```
                    DEL
           left 150/   \right 250
                BOM      MAA
        left 120/  \right 90   \right 400
             CCU     HYD          BLR
     left 200/
          COK
```

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # loads the tree drawn above
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

Run the tests with `python manage.py test` (15 tests covering all three questions).

## Where each requirement is answered

| Requirement | Location |
| --- | --- |
| Django models | [routes/models.py](routes/models.py) |
| Form to add an Airport Route (airport code, position, duration) | `AirportRouteForm` in [routes/forms.py](routes/forms.py) |
| Q1 — Nth left or right node (+ search form) | `nth_node()` in [routes/services.py](routes/services.py), `NodeSearchForm`, dashboard page |
| Q2 — Longest node based on duration | `longest_node()` in [routes/services.py](routes/services.py), analysis page |
| Q3 — Shortest node between two airports | `shortest_path()` in [routes/services.py](routes/services.py), analysis page |

## Demo walkthrough

After `seed_demo`, these are the expected results:

1. **Q1** — Dashboard → starting airport `DEL`, direction `Left`, N = `3`
   → **COK**, 470 min (`DEL → BOM → CCU → COK`).
   N = `4` correctly reports that the branch ends first.
2. **Q2** — Analysis page → **BLR**, 650 min from the root (`DEL → MAA → BLR`).
   Note this is *not* the deepest node — `COK` is 4 levels down but only 470 min.
   The longest single connection (`MAA → BLR`, 400 min) is shown underneath.
3. **Q3** — Analysis page → From `COK`, To `BLR`
   → **1120 min**, `COK → CCU → BOM → DEL → MAA → BLR` (5 hops).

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

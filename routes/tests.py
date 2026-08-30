"""
Tests covering the three questions, built on the tree from the specification
extended by one level:

                    DEL
           left 150/   \\right 250
                BOM      MAA
        left 120/  \\right 90   \\right 400
             CCU     HYD          BLR
     left 200/
          COK
"""

from django.test import TestCase
from django.urls import reverse

from .forms import AirportRouteForm
from .models import Airport, AirportRoute, Position
from .services import RouteTree, longest_node, nth_node, render_tree_diagram, shortest_path


class TreeTestCase(TestCase):
    """Shared fixture: builds the demo tree once per test."""

    ROUTES = [
        ("DEL", "BOM", Position.LEFT, 150),
        ("DEL", "MAA", Position.RIGHT, 250),
        ("BOM", "CCU", Position.LEFT, 120),
        ("BOM", "HYD", Position.RIGHT, 90),
        ("MAA", "BLR", Position.RIGHT, 400),
        ("CCU", "COK", Position.LEFT, 200),
    ]

    def setUp(self):
        self.airports = {}
        for parent, child, position, duration in self.ROUTES:
            for code in (parent, child):
                if code not in self.airports:
                    self.airports[code] = Airport.objects.create(code=code)
            AirportRoute.objects.create(
                parent=self.airports[parent],
                airport=self.airports[child],
                position=position,
                duration=duration,
            )


class NthNodeTests(TreeTestCase):
    """Question 1."""

    def test_first_left_node_is_the_left_child(self):
        result = nth_node(self.airports["DEL"], Position.LEFT, 1)
        self.assertEqual(result["airport"].code, "BOM")
        self.assertEqual(result["total_duration"], 150)

    def test_first_right_node_is_the_right_child(self):
        result = nth_node(self.airports["DEL"], Position.RIGHT, 1)
        self.assertEqual(result["airport"].code, "MAA")
        self.assertEqual(result["total_duration"], 250)

    def test_nth_left_node_walks_down_the_branch(self):
        # DEL -left-> BOM -left-> CCU -left-> COK
        result = nth_node(self.airports["DEL"], Position.LEFT, 3)
        self.assertEqual(result["airport"].code, "COK")
        self.assertEqual(result["total_duration"], 150 + 120 + 200)
        self.assertEqual(
            [airport.code for airport, _ in result["path"]],
            ["DEL", "BOM", "CCU", "COK"],
        )

    def test_returns_none_when_the_branch_ends_early(self):
        # DEL has only three left nodes; the fourth does not exist.
        self.assertIsNone(nth_node(self.airports["DEL"], Position.LEFT, 4))
        self.assertIsNone(nth_node(self.airports["HYD"], Position.LEFT, 1))


class LongestNodeTests(TreeTestCase):
    """Question 2."""

    def test_longest_node_is_the_furthest_by_duration(self):
        # DEL -> MAA -> BLR is 650, beating DEL -> BOM -> CCU -> COK at 470,
        # so the deepest node is not the answer - total duration is.
        result = longest_node()
        self.assertEqual(result["airport"].code, "BLR")
        self.assertEqual(result["total_duration"], 650)
        self.assertEqual(
            [airport.code for airport in result["path"]], ["DEL", "MAA", "BLR"]
        )

    def test_returns_none_for_an_empty_tree(self):
        AirportRoute.objects.all().delete()
        Airport.objects.all().delete()
        self.assertIsNone(longest_node())


class ShortestPathTests(TreeTestCase):
    """Question 3."""

    def test_direct_connection(self):
        result = shortest_path(self.airports["DEL"], self.airports["BOM"])
        self.assertEqual(result["total_duration"], 150)
        self.assertEqual([a.code for a in result["path"]], ["DEL", "BOM"])

    def test_path_across_branches_goes_up_then_down(self):
        # COK -> CCU -> BOM -> DEL -> MAA -> BLR
        result = shortest_path(self.airports["COK"], self.airports["BLR"])
        self.assertEqual(result["total_duration"], 200 + 120 + 150 + 250 + 400)
        self.assertEqual(
            [a.code for a in result["path"]],
            ["COK", "CCU", "BOM", "DEL", "MAA", "BLR"],
        )

    def test_same_airport_costs_nothing(self):
        result = shortest_path(self.airports["DEL"], self.airports["DEL"])
        self.assertEqual(result["total_duration"], 0)

    def test_unreachable_airport_returns_none(self):
        isolated = Airport.objects.create(code="GOI")
        self.assertIsNone(shortest_path(self.airports["DEL"], isolated))


class AirportRouteFormTests(TreeTestCase):
    """The add-route form must protect the tree invariants."""

    def test_creates_airport_and_route_together(self):
        form = AirportRouteForm(
            {
                "parent": self.airports["HYD"].pk,
                "airport_code": "goi",
                "position": Position.LEFT,
                "duration": 60,
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        airport, route = form.save()
        self.assertEqual(airport.code, "GOI")  # normalised to uppercase
        self.assertEqual(route.duration, 60)

    def test_rejects_a_second_child_on_the_same_side(self):
        form = AirportRouteForm(
            {
                "parent": self.airports["DEL"].pk,
                "airport_code": "GOI",
                "position": Position.LEFT,
                "duration": 60,
            }
        )
        self.assertFalse(form.is_valid())

    def test_rejects_a_second_root(self):
        form = AirportRouteForm({"airport_code": "GOI"})
        self.assertFalse(form.is_valid())


class SubtreeRemovalTests(TreeTestCase):
    """Removing an airport takes its whole branch with it, not just that node."""

    def test_subtree_pks_includes_all_descendants(self):
        pks = RouteTree().subtree_pks(self.airports["BOM"].pk)
        pk_to_code = {airport.pk: code for code, airport in self.airports.items()}
        self.assertEqual({pk_to_code[pk] for pk in pks}, {"BOM", "CCU", "HYD", "COK"})

    def test_removing_an_airport_deletes_its_whole_branch(self):
        response = self.client.post(
            reverse("dashboard"),
            {"action": "remove-airport", "airport": self.airports["BOM"].pk},
        )
        self.assertEqual(response.status_code, 302)
        remaining = set(Airport.objects.values_list("code", flat=True))
        self.assertEqual(remaining, {"DEL", "MAA", "BLR"})


class LongestPathFormTests(TreeTestCase):
    """Question 2's optional "To" looks up one airport instead of searching for the max."""

    def test_default_search_finds_the_longest_node(self):
        response = self.client.get(reverse("analysis"))
        self.assertEqual(response.context["longest"]["airport"].code, "BLR")
        self.assertFalse(response.context["longest_is_specific"])

    def test_explicit_to_looks_up_that_airport_instead(self):
        response = self.client.get(reverse("analysis"), {"end": self.airports["HYD"].pk})
        self.assertTrue(response.context["longest_is_specific"])
        self.assertEqual(response.context["longest"]["airport"].code, "HYD")
        self.assertEqual(response.context["longest"]["total_duration"], 150 + 90)

    def test_from_scopes_the_search_to_a_subtree(self):
        response = self.client.get(reverse("analysis"), {"start": self.airports["MAA"].pk})
        self.assertEqual(response.context["longest"]["airport"].code, "BLR")
        self.assertEqual(response.context["longest"]["total_duration"], 400)


class TreeDiagramTests(TreeTestCase):
    """The SVG diagram renders every airport, and degrades gracefully when empty."""

    def test_diagram_includes_every_airport_code(self):
        svg = render_tree_diagram()
        for code in self.airports:
            self.assertIn(f">{code}<", svg)

    def test_empty_tree_shows_a_message_not_a_crash(self):
        AirportRoute.objects.all().delete()
        Airport.objects.all().delete()
        self.assertIn("No airports yet", render_tree_diagram())


class ViewTests(TreeTestCase):
    """Smoke tests: every page renders and the answers reach the template."""

    def test_dashboard_renders_and_searches(self):
        response = self.client.post(
            reverse("dashboard"),
            {
                "action": "search-node",
                "airport": self.airports["DEL"].pk,
                "position": Position.LEFT,
                "n": 2,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result"]["airport"].code, "CCU")

    def test_analysis_shows_longest_and_shortest(self):
        response = self.client.get(
            reverse("analysis"),
            {
                "source": self.airports["COK"].pk,
                "destination": self.airports["BLR"].pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["longest"]["airport"].code, "BLR")
        self.assertEqual(response.context["shortest"]["total_duration"], 1120)

"""
Views for the Flight Routes System.

Two pages:

* ``dashboard`` - add airport routes (the form the specification requires) and
  answer Question 1 with a search form.
* ``analysis``  - display the answers to Question 2 and Question 3.
"""

from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import (
    AirportRouteForm,
    LongestPathForm,
    NodeSearchForm,
    RemoveAirportForm,
    ShortestPathForm,
)
from .models import Airport, AirportRoute
from .services import (
    RouteTree,
    longest_node,
    longest_route_edge,
    nth_node,
    render_tree_diagram,
    shortest_path,
)


def dashboard(request):
    """
    Add airport routes, run the Question 1 "Nth left/right node" search, and
    remove an airport (a cleanup helper for undoing test data - not one of
    the three questions, but needed once the form lets you build a tree).

    All three actions post to this same view, distinguished by a hidden
    ``action`` field, so the page can show the route form, the search form
    and their results together without extra URLs.
    """
    route_form = AirportRouteForm()
    search_form = NodeSearchForm()
    remove_form = RemoveAirportForm()
    result = None
    searched = False

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "add-route":
            route_form = AirportRouteForm(request.POST)
            if route_form.is_valid():
                airport, route = route_form.save()
                if route is None:
                    messages.success(request, f"Root airport {airport.code} created.")
                else:
                    messages.success(request, f"Route added: {route}.")
                # Redirect after POST so a refresh does not resubmit the form.
                return redirect("dashboard")

        elif action == "search-node":
            search_form = NodeSearchForm(request.POST)
            if search_form.is_valid():
                searched = True
                result = nth_node(
                    search_form.cleaned_data["airport"],
                    search_form.cleaned_data["position"],
                    search_form.cleaned_data["n"],
                )

        elif action == "remove-airport":
            remove_form = RemoveAirportForm(request.POST)
            if remove_form.is_valid():
                airport = remove_form.cleaned_data["airport"]
                pks = RouteTree().subtree_pks(airport.pk)
                Airport.objects.filter(pk__in=pks).delete()

                extra = len(pks) - 1
                suffix = f" and {extra} airport(s) connected below it." if extra else "."
                messages.success(request, f"Removed {airport.code}{suffix}")
                return redirect("dashboard")

    return render(
        request,
        "routes/dashboard.html",
        {
            "page": "dashboard",
            "route_form": route_form,
            "search_form": search_form,
            "remove_form": remove_form,
            "result": result,
            "searched": searched,
            "tree_diagram": render_tree_diagram(),
            "airport_count": Airport.objects.count(),
            "route_count": AirportRoute.objects.count(),
        },
    )


def analysis(request):
    """Display Question 2 (longest) and Question 3 (shortest between two airports)."""
    # One shared snapshot of the tree serves both questions - a single query
    # instead of one per algorithm.
    tree = RouteTree()

    # -- Question 2: longest node, optionally scoped to a chosen From/To -----
    longest_form = LongestPathForm(request.GET or None)
    longest_start = None
    longest_end = None
    if longest_form.is_bound and longest_form.is_valid():
        longest_start = longest_form.cleaned_data.get("start")
        longest_end = longest_form.cleaned_data.get("end")

    if longest_end is not None:
        # A specific To was picked: a tree has exactly one path between any
        # two airports, so just look that path up rather than search for a
        # maximum - there's nothing left to compare.
        effective_start = longest_start or next(iter(tree.roots()), None)
        route = shortest_path(effective_start, longest_end, tree=tree) if effective_start else None
        longest = (
            {"airport": longest_end, "total_duration": route["total_duration"], "path": route["path"]}
            if route
            else None
        )
        longest_is_specific = True
    else:
        longest = longest_node(tree=tree, start=longest_start)
        longest_is_specific = False

    # -- Question 3: shortest duration between two chosen airports -----------
    path_form = ShortestPathForm(request.GET or None)
    shortest = None
    searched = False

    if path_form.is_bound and path_form.is_valid():
        searched = True
        shortest = shortest_path(
            path_form.cleaned_data["source"],
            path_form.cleaned_data["destination"],
            tree=tree,
        )

    return render(
        request,
        "routes/analysis.html",
        {
            "page": "analysis",
            "longest_form": longest_form,
            "longest": longest,
            "longest_is_specific": longest_is_specific,
            "longest_edge": longest_route_edge(),
            "path_form": path_form,
            "shortest": shortest,
            "searched": searched,
        },
    )

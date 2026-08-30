"""
Views for the Flight Routes System.

Two pages:

* ``dashboard`` - add airport routes (the form the specification requires) and
  answer Question 1 with a search form.
* ``analysis``  - display the answers to Question 2 and Question 3.
"""

from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import AirportRouteForm, NodeSearchForm, ShortestPathForm
from .models import Airport, AirportRoute
from .services import (
    RouteTree,
    longest_node,
    longest_route_edge,
    nth_node,
    shortest_path,
    tree_outline,
)


def dashboard(request):
    """Add routes, and run the Question 1 "Nth left/right node" search."""
    route_form = AirportRouteForm()
    search_form = NodeSearchForm()
    result = None
    searched = False

    if request.method == "POST" and request.POST.get("action") == "add-route":
        route_form = AirportRouteForm(request.POST)
        if route_form.is_valid():
            airport, route = route_form.save()
            if route is None:
                messages.success(request, f"Root airport {airport.code} created.")
            else:
                messages.success(request, f"Route added: {route}.")
            # Redirect after POST so a refresh does not resubmit the form.
            return redirect("dashboard")

    elif request.method == "POST" and request.POST.get("action") == "search-node":
        search_form = NodeSearchForm(request.POST)
        if search_form.is_valid():
            searched = True
            result = nth_node(
                search_form.cleaned_data["airport"],
                search_form.cleaned_data["position"],
                search_form.cleaned_data["n"],
            )

    return render(
        request,
        "routes/dashboard.html",
        {
            "page": "dashboard",
            "route_form": route_form,
            "search_form": search_form,
            "result": result,
            "searched": searched,
            "outline": tree_outline(),
            "airport_count": Airport.objects.count(),
            "route_count": AirportRoute.objects.count(),
        },
    )


def analysis(request):
    """Display Question 2 (longest) and Question 3 (shortest between two airports)."""
    # One shared snapshot of the tree serves both questions - a single query
    # instead of one per algorithm.
    tree = RouteTree()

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
            "longest": longest_node(tree=tree),
            "longest_edge": longest_route_edge(),
            "path_form": path_form,
            "shortest": shortest,
            "searched": searched,
        },
    )

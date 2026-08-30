"""Forms for adding routes and for the Question 1 search."""

from django import forms

from .models import Airport, AirportRoute, Position, code_validator


class AirportRouteForm(forms.Form):
    """
    The "add Airport Route" form required by the specification:
    **airport code, position and duration**.

    A parent airport is also needed - a left/right position and a duration are
    meaningless without knowing what they are relative to.  Leaving the parent
    blank creates the root of the tree, which is how the very first airport
    gets added.

    The airport code is a free-text field rather than a dropdown: the reviewer
    can type a new code and the airport is created on the fly.
    """

    parent = forms.ModelChoiceField(
        queryset=Airport.objects.all(),
        required=False,
        label="Connect the new airport to",
        help_text="Leave blank only for the very first airport.",
        empty_label="– none: this is the first airport –",
    )
    airport_code = forms.CharField(
        max_length=10,
        label="New airport's code",
        validators=[code_validator],
        widget=forms.TextInput(attrs={"placeholder": "e.g. D"}),
    )
    position = forms.ChoiceField(
        choices=Position.choices,
        required=False,
        label="Which side does it connect on?",
        help_text="One Left and one Right connection per airport.",
    )
    duration = forms.IntegerField(
        min_value=1,
        required=False,
        label="Flight duration (minutes)",
        widget=forms.NumberInput(attrs={"min": 1, "placeholder": "e.g. 150"}),
    )

    def clean_airport_code(self):
        # Codes are stored and compared uppercase so "del" and "DEL" are one airport.
        return self.cleaned_data["airport_code"].strip().upper()

    def clean(self):
        data = super().clean()
        parent = data.get("parent")
        code = data.get("airport_code")
        position = data.get("position")
        duration = data.get("duration")

        if not code:
            return data

        existing = Airport.objects.filter(code=code).first()

        if parent is None:
            # Adding a root: only allowed while the tree has no root yet.
            if Airport.objects.exists() and not existing:
                raise forms.ValidationError(
                    "A root airport already exists - choose a departure airport."
                )
            if existing:
                raise forms.ValidationError(f"Airport {code} already exists.")
            return data

        # Adding a child: position and duration become mandatory.
        if not position:
            self.add_error("position", "Choose left or right.")
        if not duration:
            self.add_error("duration", "Enter the duration in minutes.")
        if self.errors:
            return data

        if existing and parent.pk == existing.pk:
            raise forms.ValidationError("An airport cannot connect to itself.")

        # Enforce the tree invariants here too, so the user sees a friendly
        # message instead of a database IntegrityError.
        if AirportRoute.objects.filter(parent=parent, position=position).exists():
            raise forms.ValidationError(
                f"{parent.code} already has a {Position(position).label.lower()} route."
            )
        if existing and AirportRoute.objects.filter(airport=existing).exists():
            raise forms.ValidationError(
                f"{code} is already connected to another airport."
            )

        return data

    def save(self):
        """Create the airport (if new) and the route edge that attaches it."""
        code = self.cleaned_data["airport_code"]
        parent = self.cleaned_data["parent"]

        airport, _ = Airport.objects.get_or_create(code=code)

        if parent is None:
            return airport, None

        route = AirportRoute.objects.create(
            parent=parent,
            airport=airport,
            position=self.cleaned_data["position"],
            duration=self.cleaned_data["duration"],
        )
        return airport, route


class RemoveAirportForm(forms.Form):
    """Deletes an airport and everything connected below it, for undoing test data."""

    airport = forms.ModelChoiceField(
        queryset=Airport.objects.all(),
        empty_label="Select an airport to remove",
        label="Remove an airport",
        help_text="Deletes it and everything connected below it.",
    )


class NodeSearchForm(forms.Form):
    """Question 1: pick an airport, a direction, and how many steps to walk."""

    airport = forms.ModelChoiceField(
        queryset=Airport.objects.all(),
        empty_label="Select an airport",
        label="Starting airport",
    )
    position = forms.ChoiceField(choices=Position.choices, label="Direction")
    n = forms.IntegerField(
        min_value=1,
        initial=1,
        label="N (number of steps)",
        widget=forms.NumberInput(attrs={"min": 1}),
    )


class LongestPathForm(forms.Form):
    """
    Question 2: find the longest path from a starting airport.

    ``end`` is optional and not part of what the algorithm needs - "longest
    node" finds its own answer, it doesn't measure between two chosen points
    like Question 3 does. It's offered anyway, purely so this form has the
    same From/To shape as Question 3: leave it blank to auto-find the
    longest path, or pick a specific airport to check the duration to just
    that one instead.
    """

    start = forms.ModelChoiceField(
        queryset=Airport.objects.all(),
        required=False,
        label="From",
        empty_label="Root airport (default)",
        help_text="Optional: search only below this airport.",
    )
    end = forms.ModelChoiceField(
        queryset=Airport.objects.all(),
        required=False,
        label="To",
        empty_label="– any airport: auto-find the longest –",
        help_text="Optional: check one airport's duration directly.",
    )


class ShortestPathForm(forms.Form):
    """Question 3: choose the two airports to measure between."""

    source = forms.ModelChoiceField(
        queryset=Airport.objects.all(), empty_label="Select", label="From"
    )
    destination = forms.ModelChoiceField(
        queryset=Airport.objects.all(), empty_label="Select", label="To"
    )

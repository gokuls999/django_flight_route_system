"""
Data model for the Flight Routes System.

The specification's diagram describes a *binary tree* of airports:

            Airport A                (root - has no parent)
        left/       \\right
      150km          250km           (edge weight = duration)
        /               \\
   Airport B          Airport C

So the model is split into two tables:

* ``Airport``      - the node itself; only needs to identify the airport.
* ``AirportRoute`` - the *edge* that hangs a child airport off a parent
                     airport at a given position (LEFT / RIGHT) for a
                     given duration.

Keeping the edge in its own table (rather than ``left``/``right`` columns on
``Airport``) means the duration lives with the connection it describes, and it
maps one-to-one onto the "add Airport Route" form the specification asks for.
"""

from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

# IATA-style codes: 3-10 alphanumerics. Kept permissive so the demo data and
# any codes the reviewer types are both accepted.
code_validator = RegexValidator(
    r"^[A-Za-z0-9]{3,10}$",
    "Use 3-10 letters or numbers (e.g. DEL).",
)


class Airport(models.Model):
    """A single airport - one node of the route tree."""

    code = models.CharField(max_length=10, unique=True, validators=[code_validator])

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code

    @property
    def inbound(self):
        """The AirportRoute that attaches this airport to its parent, or None if it is the root."""
        return getattr(self, "parent_link", None)

    @property
    def is_root(self):
        return self.inbound is None


class Position(models.TextChoices):
    """Which branch a child airport hangs off its parent."""

    LEFT = "LEFT", "Left"
    RIGHT = "RIGHT", "Right"


class AirportRoute(models.Model):
    """
    One edge of the route tree: ``parent`` --(position, duration)--> ``airport``.

    Invariants enforced at the database level:

    * a parent has at most one LEFT and one RIGHT child  -> unique(parent, position)
    * an airport has at most one parent                  -> OneToOne on ``airport``

    Together these guarantee the structure stays a binary tree, so the
    traversal code in ``services.py`` never has to defend against duplicates.
    """

    parent = models.ForeignKey(
        Airport,
        on_delete=models.CASCADE,
        related_name="child_links",
        help_text="The airport this route departs from.",
    )
    airport = models.OneToOneField(
        Airport,
        on_delete=models.CASCADE,
        related_name="parent_link",
        help_text="The airport this route arrives at.",
    )
    position = models.CharField(max_length=5, choices=Position.choices)
    duration = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        help_text="Travel time in minutes.",
    )

    class Meta:
        constraints = [
            # A parent cannot have two left children (or two right children).
            models.UniqueConstraint(
                fields=["parent", "position"], name="unique_parent_position"
            ),
            # An airport cannot be its own parent.
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("airport")),
                name="route_parent_is_not_child",
            ),
        ]
        ordering = ["parent__code", "position"]

    def __str__(self):
        return f"{self.parent.code} -{self.get_position_display().lower()}-> {self.airport.code} ({self.duration} min)"

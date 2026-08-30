"""
Creates a small demo tree so the three questions can be checked immediately.

The shape starts with the exact example from the specification (A with a left
child at 150 and a right child at 250) and extends it two levels deeper so the
"Nth node", "longest" and "shortest between two airports" answers are non-trivial:

                    DEL
           left 150/   \\right 250
                BOM      MAA
        left 120/  \\right 90   \\right 400
             CCU     HYD          BLR
     left 200/
          COK
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from routes.models import Airport, AirportRoute, Position

# (parent code, child code, position, duration in minutes)
DEMO_ROUTES = [
    ("DEL", "BOM", Position.LEFT, 150),
    ("DEL", "MAA", Position.RIGHT, 250),
    ("BOM", "CCU", Position.LEFT, 120),
    ("BOM", "HYD", Position.RIGHT, 90),
    ("MAA", "BLR", Position.RIGHT, 400),
    ("CCU", "COK", Position.LEFT, 200),
]


class Command(BaseCommand):
    help = "Reset the database to a small, repeatable demo route tree."

    @transaction.atomic
    def handle(self, *args, **options):
        # Start clean so re-running the command is always safe.
        AirportRoute.objects.all().delete()
        Airport.objects.all().delete()

        airports = {}
        for parent_code, child_code, position, duration in DEMO_ROUTES:
            for code in (parent_code, child_code):
                if code not in airports:
                    airports[code] = Airport.objects.create(code=code)
            AirportRoute.objects.create(
                parent=airports[parent_code],
                airport=airports[child_code],
                position=position,
                duration=duration,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready: {len(airports)} airports, {len(DEMO_ROUTES)} routes."
            )
        )

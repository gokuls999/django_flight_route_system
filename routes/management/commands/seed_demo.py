"""
Creates the exact demo tree shown in the specification diagram:

                    Airport A
           left 150 km/   \\right 250 km
              Airport B      Airport C
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from routes.models import Airport, AirportRoute, Position

# (parent code, child code, position, duration in minutes)
DEMO_ROUTES = [
    ("A", "B", Position.LEFT, 150),
    ("A", "C", Position.RIGHT, 250),
]


class Command(BaseCommand):
    help = "Reset the database to the demo route tree from the specification (A, B, C)."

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

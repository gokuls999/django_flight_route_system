"""Admin registration, so the data can also be inspected at /admin/."""

from django.contrib import admin

from .models import Airport, AirportRoute


@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ["code"]
    search_fields = ["code"]


@admin.register(AirportRoute)
class AirportRouteAdmin(admin.ModelAdmin):
    list_display = ["parent", "position", "airport", "duration"]
    list_filter = ["position"]
    # Avoids an N+1 query when the changelist renders the parent/child codes.
    list_select_related = ["parent", "airport"]

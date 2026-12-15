from django.contrib import admin

from .models import PlanLog, SavedTrip, Vehicle

admin.site.register(Vehicle)
admin.site.register(SavedTrip)


@admin.register(PlanLog)
class PlanLogAdmin(admin.ModelAdmin):
    list_display = ("created", "user", "start_label", "finish_label", "distance_miles", "total_fuel_cost", "stops")
    list_filter = ("created",)

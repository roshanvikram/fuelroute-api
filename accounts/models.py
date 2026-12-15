"""Per-user data: vehicle profiles, saved trips and a log of planned trips."""

from django.conf import settings
from django.db import models


class Vehicle(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vehicles")
    name = models.CharField(max_length=60)
    mpg = models.FloatField()
    max_range_miles = models.FloatField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.mpg} mpg, {self.max_range_miles} mi)"


class SavedTrip(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_trips")
    name = models.CharField(max_length=120)
    start = models.CharField(max_length=200)
    finish = models.CharField(max_length=200)
    params = models.JSONField(default=dict, blank=True)  # non-default planner options
    distance_miles = models.FloatField(default=0)
    total_fuel_cost = models.FloatField(default=0)
    stops = models.PositiveIntegerField(default=0)
    savings = models.FloatField(default=0)
    pinned = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pinned", "-created"]

    def __str__(self) -> str:
        return self.name


class PlanLog(models.Model):
    """One row per successful plan. ``user`` is null for anonymous requests."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="plans"
    )
    start = models.CharField(max_length=200)
    finish = models.CharField(max_length=200)
    start_label = models.CharField(max_length=120)
    finish_label = models.CharField(max_length=120)
    distance_miles = models.FloatField()
    total_fuel_cost = models.FloatField()
    stops = models.PositiveIntegerField()
    savings = models.FloatField(default=0)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"{self.start_label} -> {self.finish_label}"

    @classmethod
    def record(cls, user, query: dict, plan: dict) -> "PlanLog":
        s = plan["summary"]
        return cls.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            start=str(query.get("start", ""))[:200],
            finish=str(query.get("finish", ""))[:200],
            start_label=plan["route"]["start"]["label"][:120],
            finish_label=plan["route"]["finish"]["label"][:120],
            distance_miles=plan["route"]["distance_miles"],
            total_fuel_cost=s["total_fuel_cost"],
            stops=s["number_of_stops"],
            savings=max(0.0, s.get("savings_vs_naive") or 0.0),
        )

"""Fuel station model."""

from django.db import models


class GeocodeSource(models.TextChoices):
    GAZETTEER_EXACT = "gazetteer_exact", "Gazetteer (exact city match)"
    GAZETTEER_FUZZY = "gazetteer_fuzzy", "Gazetteer (fuzzy city match)"
    CENSUS = "census", "US Census batch geocoder"
    NONE = "none", "Not geocoded"


class FuelStation(models.Model):
    """A truck stop with its current retail diesel price.

    Coordinates are city-level (see README "Known limitations").
    """

    opis_id = models.PositiveIntegerField(db_index=True)
    name = models.CharField(max_length=120)
    alternate_names = models.TextField(blank=True, default="")
    address = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=2)
    rack_id = models.PositiveIntegerField(null=True, blank=True)
    price = models.DecimalField(max_digits=9, decimal_places=6)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    geocode_source = models.CharField(max_length=20, choices=GeocodeSource.choices, default=GeocodeSource.NONE)
    geocode_confidence = models.FloatField(default=0.0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["opis_id", "city", "state"], name="uniq_station_opis_city_state"),
        ]
        indexes = [
            models.Index(fields=["state"], name="station_state_idx"),
            models.Index(fields=["price"], name="station_price_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state}) ${self.price}"

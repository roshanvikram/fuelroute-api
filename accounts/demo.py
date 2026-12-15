"""The public demo account: its credentials are shown on the sign-in page on purpose.

It is created on first use and re-seeded with sample vehicles and saved trips, and it is
locked down: no password, email or name changes, no API token, no account deletion.
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model

from .models import SavedTrip, Vehicle

SAMPLE_VEHICLES = [
    ("Freightliner Cascadia", 6.8, 1200),
    ("Box truck #12", 10.0, 450),
    ("Sprinter van", 18.0, 500),
]
SAMPLE_TRIPS = [
    ("Chicago, IL", "Miami, FL", True),
    ("New York, NY", "Los Angeles, CA", False),
    ("Seattle, WA", "Dallas, TX", False),
    ("Atlanta, GA", "Denver, CO", False),
]


def is_demo(user) -> bool:
    return bool(getattr(user, "is_authenticated", False)) and user.username == settings.DEMO_EMAIL


def ensure_demo_user():
    """Get or create the demo user with the published password and top up its sample data."""
    User = get_user_model()
    user, created = User.objects.get_or_create(
        username=settings.DEMO_EMAIL, defaults={"email": settings.DEMO_EMAIL, "first_name": "Demo Driver"}
    )
    if created or not user.check_password(settings.DEMO_PASSWORD):
        user.set_password(settings.DEMO_PASSWORD)
        user.save(update_fields=["password"])
    if not Vehicle.objects.filter(user=user).exists():
        Vehicle.objects.bulk_create(Vehicle(user=user, name=n, mpg=m, max_range_miles=r) for n, m, r in SAMPLE_VEHICLES)
    if not SavedTrip.objects.filter(user=user).exists():
        SavedTrip.objects.bulk_create(
            SavedTrip(user=user, name=f"{s} → {f}", start=s, finish=f, pinned=p) for s, f, p in SAMPLE_TRIPS
        )
    return user

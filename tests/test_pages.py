"""Website: public landing + sign-in, the login-gated app, and the demo account."""

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from accounts.models import SavedTrip, Vehicle

APP_PAGES = [
    ("/app/", "Dashboard"),
    ("/app/plan/", "Route planner"),
    ("/app/trips/", "Trips &amp; history"),
    ("/app/stations/", "Station explorer"),
    ("/app/insights/", "Price insights"),
    ("/app/fleet/", "Fleet"),
    ("/app/tools/", "Calculators"),
    ("/app/developers/", "Developers"),
    ("/app/settings/", "Settings"),
]


@pytest.fixture
def client():
    return APIClient()


def demo_login(client):
    return client.post("/api/v1/auth/demo/")


def no_inline_js(html: str) -> bool:
    return "<script>" not in html


# ---------------------------------------------------------------- public pages
@pytest.mark.parametrize(
    ("path", "marker"),
    [
        ("/", "Stop paying"),
        ("/about/", "How FuelRoute finds"),
        ("/login/", "Sign in to FuelRoute"),
        ("/signup/", "Create your free account"),
    ],
)
def test_public_pages_render(client, db, path, marker):
    resp = client.get(path)
    html = resp.content.decode()
    assert resp.status_code == 200 and marker in html
    assert 'property="og:image"' in html and no_inline_js(html)


def test_landing_sets_csrf_cookie_and_shows_demo(client, db):
    resp = client.get("/")
    assert "csrftoken" in resp.cookies
    assert "Try the live demo" in resp.content.decode()


def test_login_page_publishes_demo_credentials(client, db):
    html = client.get("/login/").content.decode()
    assert settings.DEMO_EMAIL in html and settings.DEMO_PASSWORD in html


def test_old_share_links_open_the_planner(client, db):
    resp = client.get("/", {"start": "Chicago, IL", "finish": "Miami, FL"})
    assert resp.status_code == 302 and resp["Location"].startswith("/app/plan/?start=Chicago")
    assert client.get("/stations/")["Location"] == "/app/stations/"


# ---------------------------------------------------------------- gate
@pytest.mark.parametrize(("path", "_"), APP_PAGES)
def test_app_requires_login(client, db, path, _):
    resp = client.get(path)
    assert resp.status_code == 302 and resp["Location"] == f"/login/?next={path}"


@pytest.mark.parametrize(("path", "marker"), APP_PAGES)
def test_app_pages_render_when_signed_in(client, db, path, marker):
    demo_login(client)
    resp = client.get(path)
    html = resp.content.decode()
    assert resp.status_code == 200 and marker in html, path
    assert 'class="rail' in html and "Demo account" in html and no_inline_js(html)
    assert "csrftoken" in resp.cookies


def test_signed_in_user_skips_login_page(client, db):
    demo_login(client)
    assert client.get("/login/")["Location"] == "/app/"
    assert client.get("/login/", {"next": "/app/fleet/"})["Location"] == "/app/fleet/"
    assert client.get("/login/", {"next": "https://evil.example/"})["Location"] == "/app/"  # no open redirect


def test_signout_closes_the_app(client, db):
    demo_login(client)
    client.post("/api/v1/auth/logout/")
    assert client.get("/app/").status_code == 302


# ---------------------------------------------------------------- demo account
def test_demo_login_seeds_sample_data(client, db):
    body = demo_login(client).json()
    assert body["authenticated"] and body["demo"] and body["email"] == settings.DEMO_EMAIL
    assert Vehicle.objects.filter(user__username=settings.DEMO_EMAIL).count() == 3
    assert SavedTrip.objects.filter(user__username=settings.DEMO_EMAIL).count() == 4


def test_demo_published_credentials_work_even_before_first_use(client, db):
    resp = client.post(
        "/api/v1/auth/login/", {"email": settings.DEMO_EMAIL, "password": settings.DEMO_PASSWORD}, format="json"
    )
    assert resp.status_code == 200 and resp.json()["demo"] is True


def test_demo_account_is_locked_down(client, db):
    demo_login(client)
    assert client.post("/api/v1/auth/token/").status_code == 403
    assert client.patch("/api/v1/auth/me/", {"name": "Hacker"}, format="json").status_code == 403
    assert (
        client.post(
            "/api/v1/auth/password/",
            {"old_password": settings.DEMO_PASSWORD, "new_password": "Another-long-pass-9"},
            format="json",
        ).status_code
        == 403
    )
    assert client.delete("/api/v1/auth/me/", {"password": settings.DEMO_PASSWORD}, format="json").status_code == 403
    assert (
        APIClient()
        .post("/api/v1/auth/login/", {"email": settings.DEMO_EMAIL, "password": settings.DEMO_PASSWORD}, format="json")
        .status_code
        == 200
    )


def test_demo_data_is_restored_if_emptied(client, db):
    demo_login(client)
    Vehicle.objects.all().delete()
    SavedTrip.objects.all().delete()
    demo_login(APIClient())
    assert Vehicle.objects.count() == 3 and SavedTrip.objects.count() == 4


def test_demo_sign_in_100_times(db):
    """The demo flow end to end, 100 times: sign in, load the dashboard and data, sign out."""
    for i in range(100):
        c = APIClient()
        assert c.get("/app/").status_code == 302, i
        me = c.post("/api/v1/auth/demo/").json()
        assert me["authenticated"] and me["demo"], i
        assert c.get("/app/").status_code == 200, i
        assert len(c.get("/api/v1/vehicles/").json()) == 3, i
        assert len(c.get("/api/v1/trips/").json()) == 4, i
        assert c.post("/api/v1/auth/logout/").status_code == 204, i
        assert c.get("/api/v1/auth/me/").json() == {"authenticated": False}, i
    assert Vehicle.objects.count() == 3  # seeding is idempotent


# ---------------------------------------------------------------- own account: profile, password, delete
PW = "Long-enough-pass-42"


def own(client):
    client.post("/api/v1/auth/signup/", {"email": "own@example.com", "password": PW, "name": "Own"}, format="json")


def test_rename_change_password_and_delete(client, db):
    own(client)
    assert client.patch("/api/v1/auth/me/", {"name": "Robin"}, format="json").json()["name"] == "Robin"
    assert client.patch("/api/v1/auth/me/", {"name": ""}, format="json").status_code == 400
    bad = client.post(
        "/api/v1/auth/password/", {"old_password": "nope", "new_password": "Brand-new-pass-77"}, format="json"
    )
    assert bad.status_code == 400
    weak = client.post("/api/v1/auth/password/", {"old_password": PW, "new_password": "123"}, format="json")
    assert weak.status_code == 400
    ok = client.post("/api/v1/auth/password/", {"old_password": PW, "new_password": "Brand-new-pass-77"}, format="json")
    assert ok.status_code == 204
    assert client.get("/api/v1/auth/me/").json()["authenticated"] is True  # this session stays signed in
    assert client.delete("/api/v1/auth/me/", {"password": PW}, format="json").status_code == 400
    assert client.delete("/api/v1/auth/me/", {"password": "Brand-new-pass-77"}, format="json").status_code == 204
    assert (
        APIClient()
        .post("/api/v1/auth/login/", {"email": "own@example.com", "password": "Brand-new-pass-77"}, format="json")
        .status_code
        == 401
    )


# ---------------------------------------------------------------- insights
def test_insights(client, db):
    from decimal import Decimal

    from stations.models import FuelStation

    for i, (st, price) in enumerate([("TX", "3.00"), ("TX", "3.20"), ("CA", "4.50"), ("IL", "3.60")]):
        FuelStation.objects.create(
            opis_id=i,
            name=f"S{i}",
            address="x",
            city="c",
            state=st,
            price=Decimal(price),
            lat=30 + i,
            lon=-90,
            geocode_source="gazetteer_exact",
        )
    body = client.get("/api/v1/insights/").json()
    assert [s["state"] for s in body["states"]] == ["TX", "IL", "CA"]
    assert body["states"][0]["avg"] == pytest.approx(3.10)
    assert body["national"]["spread_cheapest_vs_priciest_state"] == pytest.approx(1.40)
    assert sum(b["count"] for b in body["histogram"]) == 4
    assert body["cheapest"][0]["price"] == 3.0

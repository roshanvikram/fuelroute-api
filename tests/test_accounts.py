"""Accounts (session + token auth), per-user resources, history logging and live trip replay."""

import json

import pytest
from rest_framework.test import APIClient

from accounts.models import PlanLog
from tests.test_api import OSRM_RE, osrm_body, post, stations  # noqa: F401  (fixture re-export)

PASSWORD = "Long-enough-pass-42"


@pytest.fixture
def client():
    return APIClient()


def signup(client, email="driver@example.com", **extra):
    return client.post(
        "/api/v1/auth/signup/", {"email": email, "password": PASSWORD, "name": "Dana", **extra}, format="json"
    )


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


# ---------------------------------------------------------------- auth
def test_signup_logs_in_and_me_reports_user(client, db):
    resp = signup(client, email="Driver@Example.com")
    assert resp.status_code == 201
    assert resp.json()["authenticated"] is True and resp.json()["email"] == "driver@example.com"
    me = client.get("/api/v1/auth/me/").json()
    assert me["name"] == "Dana" and me["stats"]["trips_planned"] == 0


def test_signup_rejects_duplicates_and_weak_passwords(client, db):
    signup(client)
    dup = APIClient().post("/api/v1/auth/signup/", {"email": "driver@example.com", "password": PASSWORD}, format="json")
    assert dup.status_code == 400 and "email" in dup.json()["error"]["details"]
    weak = APIClient().post("/api/v1/auth/signup/", {"email": "x@example.com", "password": "password"}, format="json")
    assert weak.status_code == 400 and "password" in weak.json()["error"]["details"]


def test_login_logout_and_wrong_password(client, db):
    signup(client)
    client.post("/api/v1/auth/logout/")
    assert client.get("/api/v1/auth/me/").json() == {"authenticated": False}
    bad = client.post("/api/v1/auth/login/", {"email": "driver@example.com", "password": "nope-nope"}, format="json")
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "authentication_failed"
    ok = client.post("/api/v1/auth/login/", {"email": "DRIVER@example.com", "password": PASSWORD}, format="json")
    assert ok.status_code == 200 and ok.json()["authenticated"] is True


def test_login_requires_csrf_from_browsers(db):
    signup(APIClient())
    strict = APIClient(enforce_csrf_checks=True)
    resp = strict.post("/api/v1/auth/login/", {"email": "driver@example.com", "password": PASSWORD}, format="json")
    assert resp.status_code == 403


def test_resources_require_login(client, db):
    for path in ("/api/v1/vehicles/", "/api/v1/trips/", "/api/v1/history/", "/api/v1/auth/token/"):
        assert client.get(path).status_code in (401, 403, 405)
    assert client.post(
        "/api/v1/vehicles/", {"name": "x", "mpg": 7, "max_range_miles": 600}, format="json"
    ).status_code in (401, 403)


def test_token_auth_rotate_and_revoke(client, db):
    signup(client)
    key = client.post("/api/v1/auth/token/").json()["token"]
    api = APIClient(HTTP_AUTHORIZATION=f"Token {key}")
    assert api.get("/api/v1/auth/me/").json()["has_token"] is True
    new_key = client.post("/api/v1/auth/token/").json()["token"]
    assert new_key != key
    assert APIClient(HTTP_AUTHORIZATION=f"Token {key}").get("/api/v1/auth/me/").status_code == 401
    client.delete("/api/v1/auth/token/")
    assert APIClient(HTTP_AUTHORIZATION=f"Token {new_key}").get("/api/v1/auth/me/").status_code == 401


# ---------------------------------------------------------------- garage & trips
def test_vehicles_are_private_and_validated(client, db):
    signup(client)
    assert (
        client.post("/api/v1/vehicles/", {"name": "Semi", "mpg": 0, "max_range_miles": 600}, format="json").status_code
        == 400
    )
    v = client.post("/api/v1/vehicles/", {"name": "Semi", "mpg": 6.5, "max_range_miles": 900}, format="json").json()
    other = APIClient()
    signup(other, email="other@example.com")
    assert other.get("/api/v1/vehicles/").json() == []
    assert other.delete(f"/api/v1/vehicles/{v['id']}/").status_code == 404
    assert client.patch(f"/api/v1/vehicles/{v['id']}/", {"mpg": 7}, format="json").json()["mpg"] == 7
    assert client.delete(f"/api/v1/vehicles/{v['id']}/").status_code == 204


def test_saved_trips_pin_order_and_param_whitelist(client, db):
    signup(client)
    a = client.post(
        "/api/v1/trips/",
        {"name": "A", "start": "Chicago, IL", "finish": "Miami, FL", "params": {"mpg": "8", "evil": 1}},
        format="json",
    ).json()
    client.post("/api/v1/trips/", {"name": "B", "start": "Austin, TX", "finish": "Houston, TX"}, format="json")
    assert a["params"] == {"mpg": "8"}
    client.patch(f"/api/v1/trips/{a['id']}/", {"pinned": True}, format="json")
    assert [t["name"] for t in client.get("/api/v1/trips/").json()] == ["A", "B"]


def test_plans_are_logged_to_history_and_activity(client, stations, http):  # noqa: F811
    http.get(OSRM_RE, json=osrm_body())
    signup(client)
    assert post(client).status_code == 200
    post(client, history=False)  # comparison calls don't pollute history
    hist = client.get("/api/v1/history/").json()
    assert len(hist) == 1 and hist[0]["start_label"] == "Chicago, IL"
    assert client.get("/api/v1/auth/me/").json()["stats"]["trips_planned"] == 1
    anon = APIClient()
    post(anon)
    assert PlanLog.objects.filter(user__isnull=True).count() == 1
    feed = anon.get("/api/v1/live/activity/").json()
    assert feed["today"]["plans"] == 2 and "user" not in feed["recent"][0]
    client.delete("/api/v1/history/")
    assert client.get("/api/v1/history/").json() == [] and PlanLog.objects.count() == 2


# ---------------------------------------------------------------- live replay
def test_live_trip_streams_ticks_refuels_and_arrival(client, stations, http):  # noqa: F811
    http.get(OSRM_RE, json=osrm_body())
    resp = client.get(
        "/api/v1/live/trip/",
        {"start": "Chicago, IL", "finish": "St. Louis, MO", "speed": 40, "stop_penalty": 0},
        HTTP_ACCEPT="text/event-stream",
    )
    assert resp.status_code == 200 and resp["Content-Type"].startswith("text/event-stream")
    events = parse_sse(b"".join(resp.streaming_content).decode())
    kinds = [k for k, _ in events]
    assert kinds[0] == "start" and kinds[-1] == "arrive" and "refuel" in kinds
    ticks = [d for k, d in events if k == "tick"]
    miles = [t["mile"] for t in ticks]
    assert miles == sorted(miles) and miles[-1] == pytest.approx(300.0)
    assert all(0 <= t["fuel_gallons"] <= 50 for t in ticks)
    plan = post(client, stop_penalty=0).json()
    assert events[-1][1]["spent"] == pytest.approx(plan["summary"]["total_fuel_cost"])
    assert PlanLog.objects.count() == 1  # the replay itself is not logged


def test_live_trip_resume_skips_passed_stops(client, stations, http):  # noqa: F811
    http.get(OSRM_RE, json=osrm_body())
    resp = client.get(
        "/api/v1/live/trip/", {"start": "Chicago, IL", "finish": "St. Louis, MO", "from_mile": 250, "speed": 500}
    )
    events = parse_sse(b"".join(resp.streaming_content).decode())
    assert all(d["mile_marker"] > 250 for k, d in events if k == "refuel")
    assert events[1][1]["mile"] > 250


def test_live_trip_errors_are_envelopes(client, stations):  # noqa: F811
    resp = client.get("/api/v1/live/trip/", {"start": "Toronto, ON", "finish": "St. Louis, MO"})
    assert resp.status_code == 400 and resp.json()["error"]["code"] == "outside_usa"
    sse = client.get(
        "/api/v1/live/trip/", {"start": "Toronto, ON", "finish": "St. Louis, MO"}, HTTP_ACCEPT="text/event-stream"
    )
    assert sse.status_code == 400 and sse.content.startswith(b"event: error")
    bad = client.get("/api/v1/live/trip/", {"start": "Chicago, IL", "finish": "St. Louis, MO", "speed": "fast"})
    assert bad.status_code == 400

"""Website pages: a public landing page and sign-in, and the app behind a login."""

from __future__ import annotations

from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie

from accounts.demo import is_demo


@ensure_csrf_cookie
def landing(request: HttpRequest) -> HttpResponse:
    # old share links (/?start=..&finish=..) open the planner
    if request.GET.get("start") or request.GET.get("finish"):
        return redirect(f"/app/plan/?{urlencode(request.GET)}")
    return render(request, "landing.html", {"page": "home"})


def _next_url(request: HttpRequest) -> str:
    nxt = request.GET.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, require_https=request.is_secure()):
        return nxt
    return settings.LOGIN_REDIRECT_URL


@ensure_csrf_cookie
def auth_page(request: HttpRequest, mode: str) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect(_next_url(request))
    return render(
        request,
        "auth.html",
        {
            "page": mode,
            "mode": mode,
            "next": _next_url(request),
            "demo_email": settings.DEMO_EMAIL,
            "demo_password": settings.DEMO_PASSWORD,
        },
    )


def app_page(template: str, page: str):
    @login_required
    @ensure_csrf_cookie
    def view(request: HttpRequest) -> HttpResponse:
        user = request.user
        name = user.first_name or user.email.split("@")[0]
        return render(
            request,
            template,
            {"page": page, "is_demo": is_demo(user), "user_name": name, "user_initial": name[:1].upper()},
        )

    view.__name__ = f"app_{page}"
    return view

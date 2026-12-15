"""Root URL configuration."""

from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from . import pages

urlpatterns = [
    # browsers request /favicon.ico on pages without an icon link (Swagger, printable map)
    path("favicon.ico", RedirectView.as_view(url=static("img/favicon.svg"), permanent=True)),
    path("", pages.landing, name="home"),
    path("login/", pages.auth_page, {"mode": "login"}, name="login-page"),
    path("signup/", pages.auth_page, {"mode": "signup"}, name="signup-page"),
    path("app/", pages.app_page("app/dashboard.html", "dashboard"), name="app-dashboard"),
    path("app/plan/", pages.app_page("index.html", "planner"), name="app-plan"),
    path("app/trips/", pages.app_page("app/trips.html", "trips"), name="app-trips"),
    path("app/stations/", pages.app_page("stations.html", "stations"), name="app-stations"),
    path("app/insights/", pages.app_page("app/insights.html", "insights"), name="app-insights"),
    path("app/fleet/", pages.app_page("app/fleet.html", "fleet"), name="app-fleet"),
    path("app/tools/", pages.app_page("app/tools.html", "tools"), name="app-tools"),
    path("app/developers/", pages.app_page("app/developers.html", "developers"), name="app-developers"),
    path("app/settings/", pages.app_page("app/settings.html", "settings"), name="app-settings"),
    # old public URLs
    path("stations/", RedirectView.as_view(url="/app/stations/", permanent=False), name="stations-page"),
    path("about/", TemplateView.as_view(template_name="about.html", extra_context={"page": "about"}), name="about"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

handler404 = "api.exceptions.json_404"
handler500 = "api.exceptions.json_500"

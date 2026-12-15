"""Root URL configuration."""

from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    # browsers request /favicon.ico on pages without an icon link (Swagger, printable map)
    path("favicon.ico", RedirectView.as_view(url=static("img/favicon.svg"), permanent=True)),
    path("", TemplateView.as_view(template_name="index.html", extra_context={"page": "planner"}), name="home"),
    path(
        "stations/",
        TemplateView.as_view(template_name="stations.html", extra_context={"page": "stations"}),
        name="stations-page",
    ),
    path("about/", TemplateView.as_view(template_name="about.html", extra_context={"page": "about"}), name="about"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

handler404 = "api.exceptions.json_404"
handler500 = "api.exceptions.json_500"

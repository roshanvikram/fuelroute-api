from django.urls import path

from . import views

urlpatterns = [
    path("route/", views.RouteView.as_view(), name="route"),
    path("route/map/", views.RouteMapView.as_view(), name="route-map"),
    path("stations/", views.StationListView.as_view(), name="stations"),
    path("stations/points/", views.StationPointsView.as_view(), name="station-points"),
    path("places/", views.PlacesView.as_view(), name="places"),
    path("stats/", views.StatsView.as_view(), name="stats"),
    path("health/", views.HealthView.as_view(), name="health"),
]

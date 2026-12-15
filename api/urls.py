from django.urls import include, path
from rest_framework.routers import SimpleRouter

from accounts import views as account_views

from . import views

router = SimpleRouter()
router.register("vehicles", account_views.VehicleViewSet, basename="vehicle")
router.register("trips", account_views.SavedTripViewSet, basename="trip")

urlpatterns = [
    path("auth/signup/", account_views.SignupView.as_view(), name="signup"),
    path("auth/login/", account_views.LoginView.as_view(), name="login"),
    path("auth/logout/", account_views.LogoutView.as_view(), name="logout"),
    path("auth/demo/", account_views.DemoLoginView.as_view(), name="demo-login"),
    path("auth/me/", account_views.MeView.as_view(), name="me"),
    path("auth/password/", account_views.PasswordView.as_view(), name="password"),
    path("auth/token/", account_views.TokenView.as_view(), name="token"),
    path("history/", account_views.HistoryView.as_view(), name="history"),
    path("live/activity/", account_views.ActivityView.as_view(), name="activity"),
    path("live/trip/", views.LiveTripView.as_view(), name="live-trip"),
    path("", include(router.urls)),
    path("route/", views.RouteView.as_view(), name="route"),
    path("route/map/", views.RouteMapView.as_view(), name="route-map"),
    path("stations/", views.StationListView.as_view(), name="stations"),
    path("stations/points/", views.StationPointsView.as_view(), name="station-points"),
    path("places/", views.PlacesView.as_view(), name="places"),
    path("stats/", views.StatsView.as_view(), name="stats"),
    path("insights/", views.InsightsView.as_view(), name="insights"),
    path("health/", views.HealthView.as_view(), name="health"),
]

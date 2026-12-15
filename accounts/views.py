"""Session auth for the website, token auth for API clients, and per-user resources."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import authenticate, login, logout
from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import PlanLog, SavedTrip, Vehicle
from .serializers import (
    ActivitySerializer,
    LoginSerializer,
    PlanLogSerializer,
    SavedTripSerializer,
    SignupSerializer,
    VehicleSerializer,
)

MeSerializer = inline_serializer(
    "Me",
    {
        "authenticated": serializers.BooleanField(),
        "email": serializers.EmailField(required=False),
        "name": serializers.CharField(required=False),
        "stats": serializers.DictField(required=False),
    },
)


def me_payload(user) -> dict:
    if not getattr(user, "is_authenticated", False):
        return {"authenticated": False}
    agg = PlanLog.objects.filter(user=user).aggregate(
        n=Count("id"), miles=Sum("distance_miles"), spent=Sum("total_fuel_cost"), saved=Sum("savings")
    )
    return {
        "authenticated": True,
        "email": user.email,
        "name": user.first_name or user.email.split("@")[0],
        "joined": user.date_joined,
        "has_token": Token.objects.filter(user=user).exists(),
        "stats": {
            "trips_planned": agg["n"] or 0,
            "miles_planned": round(agg["miles"] or 0, 1),
            "fuel_cost": round(agg["spent"] or 0, 2),
            "savings_vs_naive": round(agg["saved"] or 0, 2),
            "saved_trips": SavedTrip.objects.filter(user=user).count(),
            "vehicles": Vehicle.objects.filter(user=user).count(),
        },
    }


@method_decorator(csrf_protect, name="dispatch")
class AuthThrottled(APIView):
    """Signup/login: rate limited, and CSRF-checked even though the caller is anonymous
    (DRF only enforces CSRF for already-authenticated sessions; this blocks login CSRF)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class SignupView(AuthThrottled):
    @extend_schema(
        summary="Create an account (logs you in)",
        request=SignupSerializer,
        responses={201: MeSerializer},
        tags=["auth"],
    )
    def post(self, request: Request) -> Response:
        ser = SignupSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.save()
        login(request._request, user)
        return Response(me_payload(user), status=status.HTTP_201_CREATED)


class LoginView(AuthThrottled):
    @extend_schema(
        summary="Log in with email and password", request=LoginSerializer, responses={200: MeSerializer}, tags=["auth"]
    )
    def post(self, request: Request) -> Response:
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = authenticate(
            request._request,
            username=ser.validated_data["email"].strip().lower(),
            password=ser.validated_data["password"],
        )
        if user is None:
            raise AuthenticationFailed("Wrong email or password.")
        login(request._request, user)
        return Response(me_payload(user))


class LogoutView(APIView):
    @extend_schema(summary="Log out", request=None, responses={204: None}, tags=["auth"])
    def post(self, request: Request) -> Response:
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MeView(APIView):
    @extend_schema(summary="Current user and personal stats", responses={200: MeSerializer}, tags=["auth"])
    def get(self, request: Request) -> Response:
        return Response(me_payload(request.user))


class TokenView(APIView):
    """API token for scripts: send ``Authorization: Token <key>``."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Create or rotate your API token (shown once)",
        request=None,
        responses={201: inline_serializer("TokenKey", {"token": serializers.CharField()})},
        tags=["auth"],
    )
    def post(self, request: Request) -> Response:
        Token.objects.filter(user=request.user).delete()
        token = Token.objects.create(user=request.user)
        return Response({"token": token.key}, status=status.HTTP_201_CREATED)

    @extend_schema(summary="Revoke your API token", responses={204: None}, tags=["auth"])
    def delete(self, request: Request) -> Response:
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OwnedViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):  # fmt: skip
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None
    limit = 100

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user)

    def perform_create(self, serializer):
        if self.get_queryset().count() >= self.limit:
            raise serializers.ValidationError({"detail": f"You can keep at most {self.limit}."})
        serializer.save(user=self.request.user)


@extend_schema(tags=["garage"])
class VehicleViewSet(OwnedViewSet):
    queryset = Vehicle.objects.all()
    serializer_class = VehicleSerializer
    limit = 20


@extend_schema(tags=["trips"])
class SavedTripViewSet(OwnedViewSet):
    queryset = SavedTrip.objects.all()
    serializer_class = SavedTripSerializer


class HistoryView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Your 30 most recent plans", responses={200: PlanLogSerializer(many=True)}, tags=["trips"])
    def get(self, request: Request) -> Response:
        rows = PlanLog.objects.filter(user=request.user)[:30]
        return Response(PlanLogSerializer(rows, many=True).data)

    @extend_schema(summary="Clear your plan history", responses={204: None}, tags=["trips"])
    def delete(self, request: Request) -> Response:
        PlanLog.objects.filter(user=request.user).update(user=None)  # keep anonymous global stats
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivityView(APIView):
    """Live feed: what is being planned right now (anonymous)."""

    @extend_schema(
        summary="Recent plans by everyone (anonymous) and today's totals",
        responses={
            200: inline_serializer(
                "ActivityFeed", {"recent": ActivitySerializer(many=True), "today": serializers.DictField()}
            )
        },
        tags=["live"],
    )
    def get(self, request: Request) -> Response:
        since = timezone.now() - timedelta(hours=24)
        agg = PlanLog.objects.filter(created__gte=since).aggregate(
            n=Count("id"), saved=Sum("savings"), miles=Sum("distance_miles")
        )
        return Response(
            {
                "recent": ActivitySerializer(PlanLog.objects.all()[:8], many=True).data,
                "today": {
                    "plans": agg["n"] or 0,
                    "savings": round(agg["saved"] or 0, 2),
                    "miles": round(agg["miles"] or 0),
                },
            },
            headers={"Cache-Control": "no-store"},
        )

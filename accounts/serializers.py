from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import PlanLog, SavedTrip, Vehicle

User = get_user_model()


class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128, style={"input_type": "password"})
    name = serializers.CharField(max_length=60, required=False, allow_blank=True)

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        try:
            validate_password(attrs["password"], User(username=attrs["email"], email=attrs["email"]))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated):
        return User.objects.create_user(
            username=validated["email"],
            email=validated["email"],
            password=validated["password"],
            first_name=validated.get("name", "").strip(),
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, max_length=128, style={"input_type": "password"})


class VehicleSerializer(serializers.ModelSerializer):
    mpg = serializers.FloatField(min_value=1, max_value=150)
    max_range_miles = serializers.FloatField(min_value=50, max_value=3000)

    class Meta:
        model = Vehicle
        fields = ["id", "name", "mpg", "max_range_miles", "created"]
        read_only_fields = ["id", "created"]


class SavedTripSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedTrip
        fields = [
            "id", "name", "start", "finish", "params", "distance_miles", "total_fuel_cost",
            "stops", "savings", "pinned", "created",
        ]  # fmt: skip
        read_only_fields = ["id", "created"]

    def validate_params(self, value):
        if not isinstance(value, dict) or len(value) > 12:
            raise serializers.ValidationError("params must be a small object of planner options.")
        allowed = {"mpg", "max_range_miles", "corridor_miles", "stop_penalty", "start_fuel_fraction", "include_detour"}
        return {k: v for k, v in value.items() if k in allowed}


class PlanLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanLog
        fields = [
            "id", "start", "finish", "start_label", "finish_label", "distance_miles",
            "total_fuel_cost", "stops", "savings", "created",
        ]  # fmt: skip


class ActivitySerializer(serializers.ModelSerializer):
    """Public, anonymous view of a plan: city labels and numbers only."""

    class Meta:
        model = PlanLog
        fields = ["start_label", "finish_label", "distance_miles", "total_fuel_cost", "stops", "savings", "created"]

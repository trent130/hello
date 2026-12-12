from rest_framework import serializers
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password

from .models import CustomUser, ProviderApplication


class CustomUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = CustomUser
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "password",
            "user_type",
            "provider_status",
        ]
        read_only_fields = ["id", "user_type", "provider_status"]

    def validate_password(self, value):
        candidate = CustomUser(
            email=self.initial_data.get("email", ""),
            username=self.initial_data.get("username", ""),
            first_name=self.initial_data.get("first_name", ""),
            last_name=self.initial_data.get("last_name", ""),
        )
        validate_password(value, user=candidate)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password")
        validated_data["email"] = CustomUser.objects.normalize_email(validated_data["email"])
        user = CustomUser(**validated_data)
        user.set_password(password)
        user.save()
        return user


class ProviderApplicationSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)

    class Meta:
        model = ProviderApplication
        fields = [
            "id",
            "user",
            "requested_type",
            "organization_name",
            "phone_number",
            "message",
            "status",
            "review_notes",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = ["id", "user", "status", "review_notes", "reviewed_at", "created_at"]

    def validate(self, attrs):
        user = self.context["request"].user
        if user.provider_status == "approved":
            raise serializers.ValidationError("This account is already an approved provider.")
        if ProviderApplication.objects.filter(user=user, status="pending").exists():
            raise serializers.ValidationError(
                "You already have a provider application under review."
            )
        return attrs


class LoginSerializer(serializers.Serializer):  # Use Serializer instead of ModelSerializer
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        email = data.get("email")  # Use parentheses instead of brackets
        password = data.get("password")

        # print(f"attempting to validate with: {email}")
        # Authenticate the user
        user = authenticate(request=self.context.get("request"), username=email, password=password)

        if user is None:
            raise serializers.ValidationError(
                "Invalid email or password"
            )  # Use ValidationError instead of ValueError

        data["user"] = user
        return data

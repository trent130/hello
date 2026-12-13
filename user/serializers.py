import binascii

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from .models import CustomUser, ProviderApplication

# A sane upper bound: hashing and storing multi-kilobyte passwords is pure
# resource abuse, and no password manager needs more than this.
MAX_PASSWORD_LENGTH = 128


class CustomUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=MAX_PASSWORD_LENGTH
    )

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

    def validate_email(self, value):
        email = CustomUser.objects.normalize_email(value.strip())
        # The model's unique constraint is case-sensitive; one mailbox must
        # map to one account ("User@Example.com" == "user@example.com").
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return email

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


class ProviderApplicationReviewSerializer(serializers.Serializer):
    """Staff review body. A serializer keeps ``null``/array bodies at 400."""

    status = serializers.ChoiceField(choices=["approved", "rejected"])
    review_notes = serializers.CharField(required=False, allow_blank=True, default="")


class LoginSerializer(serializers.Serializer):  # Use Serializer instead of ModelSerializer
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        email = data.get("email", "").strip()  # Use parentheses instead of brackets
        password = data.get("password")

        # Authenticate against the stored spelling so legacy mixed-case rows
        # still log in; an unknown address keeps ModelBackend's dummy-hash
        # timing, so there is no enumeration oracle.
        stored_email = (
            CustomUser.objects.filter(email__iexact=email).values_list("email", flat=True).first()
            or email
        )
        user = authenticate(
            request=self.context.get("request"), username=stored_email, password=password
        )

        if user is None:
            raise serializers.ValidationError(
                "Invalid email or password"
            )  # Use ValidationError instead of ValueError

        data["user"] = user
        return data


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=MAX_PASSWORD_LENGTH
    )

    def validate(self, attrs):
        invalid = serializers.ValidationError(
            {"token": ["This reset link is invalid or has expired."]}
        )
        try:
            user = CustomUser.objects.get(pk=force_str(urlsafe_base64_decode(attrs["uid"])))
        except (
            CustomUser.DoesNotExist,
            DjangoValidationError,
            ValueError,
            TypeError,
            OverflowError,
            UnicodeDecodeError,
            binascii.Error,
        ) as exc:
            raise invalid from exc
        if not default_token_generator.check_token(user, attrs["token"]):
            raise invalid
        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc
        attrs["user"] = user
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=MAX_PASSWORD_LENGTH
    )

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        try:
            validate_password(value, user=self.context["request"].user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def save(self):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user

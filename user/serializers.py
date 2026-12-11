from rest_framework import serializers
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password

from .models import (
    Agent,
    Client,
    Owner,
    CustomUser,
    ProviderApplication,
    Verification,
    Appointment,
    Tenant,
)


class OwnerSerializer(serializers.ModelSerializer):
    property_details = serializers.SerializerMethodField()
    properties = serializers.PrimaryKeyRelatedField(read_only=True, source="properties.id")
    user = serializers.StringRelatedField()
    phone_number = serializers.SerializerMethodField()

    class Meta:
        model = Owner
        fields = ["id", "properties", "user", "property_details", "phone_number"]

    def get_property_details(self, obj):
        # Implement this method to return property details if needed
        return obj.properties.title if obj.properties else None

    def get_phone_number(self, obj):
        """Only the owner themselves (or staff) may see the contact number."""
        request = self.context.get("request")
        viewer = getattr(request, "user", None)
        if viewer and viewer.is_authenticated and (viewer.is_staff or viewer.pk == obj.owner_id):
            return obj.phone_number.as_e164 if obj.phone_number else None
        return None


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
        Tenant.objects.get_or_create(
            name=user,
            defaults={
                "email": user.email,
            },
        )
        return user


class ChangeUserTypeSerializer(serializers.ModelSerializer):
    new_user_type = serializers.ChoiceField(choices=CustomUser.USER_TYPES)

    class Meta:
        model = CustomUser
        fields = ["new_user_type"]

    def update(self, instance, validated_data):
        new_user_type = validated_data["new_user_type"]

        instance.apply_for_type_change(new_user_type)
        return instance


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


class AgentSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(source="agent", read_only=True)

    class Meta:
        model = Agent
        fields = ["id", "user", "phone_number", "dob", "listings", "is_available"]


class ClientSerializer(serializers.ModelSerializer):
    tenant = CustomUserSerializer(source="customer", read_only=True)

    class Meta:
        model = Client
        fields = ["id", "tenant", "phone_number", "has_paid"]


class AppointmentSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "user",
            "appointment_date",
            "appointment_status",
            "set_at",
            "property_set",
            "purpose",
        ]


class VerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Verification
        fields = ["status", "token", "is_verified", "expires", "created_at", "user"]
        read_only_fields = ["token", "is_verified", "created_at", "user", "status", "expires"]

    def validate(self, data):
        verification_instance = self.instance
        if verification_instance:
            if verification_instance.is_token_expired():
                raise serializers.ValidationError("Token expired")

            if verification_instance and verification_instance.is_verified:
                raise serializers.ValidationError("User with this token already verified")

        return data

    def save(self, **kwargs):
        instance = super().save(**kwargs)
        if not instance.is_verified and not instance.is_token_expired():
            instance.is_verified = True
            instance.status = "verified"
        elif not instance.is_verified and instance.is_token_expired():
            instance.status = "rejected"
        else:
            instance.status = "pending"
        instance.save()
        return instance


class TenantSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(source="name", read_only=True)
    rent_status = serializers.PrimaryKeyRelatedField(read_only=True)
    rent_status_summary = serializers.SerializerMethodField()
    has_paid = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = [
            "user",
            "email",
            "phone_number",
            "lease_agreement",
            "rent_status",
            "rent_status_summary",
            "has_paid",
        ]

    def get_rent_status_summary(self, obj):
        payment = getattr(obj, "rent_status", None)
        if not payment:
            return None
        return {
            "id": payment.pk,
            "price": str(payment.price),
            "payment_mode": payment.payment_mode,
            "description": payment.description,
            "added_at": payment.added_at,
            "updated_at": payment.updated_at,
        }

    def get_has_paid(self, obj):
        return bool(obj.has_paid)

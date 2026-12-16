from functools import partial

from PIL import Image as PillowImage
from django.db import transaction
from rest_framework import serializers
from django.utils import timezone
from .models import Favorite, Inquiry, Property, PropertyFeature, Image, Notification, PropertyOffer
from fcm_django.models import FCMDevice


class PropertyOwnerSerializer(serializers.Serializer):
    """Public owner information attached to a listing payload."""

    id = serializers.UUIDField(read_only=True)
    user = serializers.CharField(source="username", read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)


class PropertyFeaturesSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyFeature
        fields = ["feature_name", "feature_value"]


class ImageSerializer(serializers.ModelSerializer):
    image_alt = serializers.CharField(max_length=300)

    class Meta:
        model = Image
        fields = ["id", "image", "image_alt", "is_cover", "display_order"]

    def validate_image(self, value):
        max_upload_bytes = 10 * 1024 * 1024
        if getattr(value, "size", 0) > max_upload_bytes:
            raise serializers.ValidationError("Images must be 10 MB or smaller.")

        content_type = (getattr(value, "content_type", "") or "").lower()
        if content_type and content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise serializers.ValidationError("Only JPEG, PNG, and WebP images are allowed.")

        try:
            with PillowImage.open(value) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    raise serializers.ValidationError(
                        "Only JPEG, PNG, and WebP images are allowed."
                    )
                if image.width > 8000 or image.height > 8000:
                    raise serializers.ValidationError(
                        "Images must not exceed 8000 pixels in either dimension."
                    )
                image.verify()
                extension = "jpg" if image.format == "JPEG" else image.format.lower()
                value.name = f"upload.{extension}"
        except serializers.ValidationError:
            raise
        except (OSError, SyntaxError, ValueError, PillowImage.DecompressionBombError) as exc:
            raise serializers.ValidationError("Upload a valid image file.") from exc
        finally:
            if hasattr(value, "seek"):
                value.seek(0)
        return value


class PropertySerializer(serializers.ModelSerializer):
    features = PropertyFeaturesSerializer(many=True, required=False)
    owners = serializers.SerializerMethodField()
    images = ImageSerializer(many=True, required=False)
    description = serializers.CharField(max_length=10000)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            "slug",
            "title",
            "owners",
            "description",
            "price",
            "currency",
            "listing_type",
            "property_type",
            "status",
            "moderation_status",
            "bedrooms",
            "bathrooms",
            "area_sqm",
            "city",
            "county",
            "neighborhood",
            "address",
            "listed_at",
            "updated_at",
            "images",
            "features",
            "created_by_name",
            "is_featured",
        ]
        read_only_fields = [
            "slug",
            "owners",
            "listed_at",
            "updated_at",
            "moderation_status",
            "created_by_name",
            "is_featured",
        ]

    def validate_title(self, value):
        # The title is interpolated into email Subjects; CR/LF would make the
        # SMTP backend reject the header.
        if "\r" in value or "\n" in value:
            raise serializers.ValidationError("The title must not contain line breaks.")
        return value

    def validate_images(self, value):
        if len(value) > 20:
            raise serializers.ValidationError("A listing may contain at most 20 images.")
        return value

    def validate_features(self, value):
        if len(value) > 50:
            raise serializers.ValidationError("A listing may contain at most 50 features.")
        return value

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("The property price must be greater than zero.")
        return value

    def validate_bedrooms(self, value):
        if value > 100:
            raise serializers.ValidationError("A listing can have at most 100 bedrooms.")
        return value

    def validate_bathrooms(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Bathrooms must be between 0 and 100.")
        return value

    def validate_status(self, value):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_staff = bool(user and user.is_staff)
        if value == "sold" and not is_staff:
            raise serializers.ValidationError("Only staff can mark a listing as sold.")
        # Once staff mark a listing sold, providers must not undo it by
        # patching the status back. Relisting means creating a new listing.
        if self.instance is not None and self.instance.status == "sold" and value != "sold" and not is_staff:
            raise serializers.ValidationError(
                "Only staff can change the status of a sold listing."
            )
        return value

    def validate_currency(self, value):
        if len(value) != 3 or value != value.upper() or not value.isalpha():
            raise serializers.ValidationError("Currency must be a three-letter uppercase code.")
        return value

    def get_created_by_name(self, obj):
        if not obj.created_by:
            return None
        return obj.created_by.get_full_name() or obj.created_by.username

    def get_owners(self, obj):
        if not obj.created_by:
            return []
        return [PropertyOwnerSerializer(obj.created_by).data]

    def create(self, validated_data):
        features_data = validated_data.pop("features", [])
        images_data = validated_data.pop("images", [])

        with transaction.atomic():
            property_instance = Property.objects.create(**validated_data)

            for feature_data in features_data:
                PropertyFeature.objects.create(property=property_instance, **feature_data)

            for image_data in images_data:
                Image.objects.create(property=property_instance, **image_data)

        return property_instance

    def update(self, instance, validated_data):
        features_data = validated_data.pop("features", None)
        images_data = validated_data.pop("images", None)

        changed_fields = []
        for field_name, value in validated_data.items():
            if getattr(instance, field_name) != value:
                setattr(instance, field_name, value)
                changed_fields.append(field_name)
        if changed_fields:
            instance.save(update_fields=[*changed_fields, "updated_at"])

        if features_data is not None:
            instance.features.all().delete()
            for feature_data in features_data:
                PropertyFeature.objects.create(property=instance, **feature_data)

        if images_data is not None:
            old_images = list(instance.images.all())
            instance.images.all().delete()
            for old_image in old_images:
                if old_image.image:
                    transaction.on_commit(partial(old_image.image.delete, save=False))
            for image_data in images_data:
                Image.objects.create(property=instance, **image_data)

        return instance


class PropertyModerationSerializer(serializers.Serializer):
    moderation_status = serializers.ChoiceField(choices=Property.MODERATION_STATUS_CHOICES)


class FCMDeviceSerializer(serializers.ModelSerializer):
    MAX_REGISTRATION_ID_LENGTH = 1024

    user = serializers.PrimaryKeyRelatedField(read_only=True)
    # Uniqueness is handled by the view (idempotent per user, generic error otherwise).
    registration_id = serializers.CharField()

    class Meta:
        model = FCMDevice
        fields = [
            "user",
            "registration_id",
            "name",
            "device_id",
            "type",
            "date_created",
        ]

    def validate_registration_id(self, value):
        # The fcm_django column is a TextField; keep stored tokens bounded (EI-10).
        if len(value) > self.MAX_REGISTRATION_ID_LENGTH:
            raise serializers.ValidationError(
                f"Ensure this field has no more than {self.MAX_REGISTRATION_ID_LENGTH} characters."
            )
        return value


class NotificationSerializer(serializers.ModelSerializer):
    user = serializers.StringRelatedField()

    class Meta:
        model = Notification
        fields = ["user", "message"]


class NotificationMiniSerializer(serializers.ModelSerializer):
    user = serializers.StringRelatedField()

    class Meta:
        model = Notification
        fields = ["id", "message", "user", "received_at", "is_read"]


class FavoriteSerializer(serializers.ModelSerializer):
    property_slug = serializers.CharField(source="property.slug", read_only=True)
    property_details = PropertySerializer(source="property", read_only=True)

    class Meta:
        model = Favorite
        fields = ["id", "property", "property_slug", "property_details", "created_at"]
        read_only_fields = ["id", "property_slug", "created_at"]


class InquirySerializer(serializers.ModelSerializer):
    property_slug = serializers.CharField(source="property.slug", read_only=True)
    seeker_name = serializers.SerializerMethodField(read_only=True)
    seeker_email = serializers.EmailField(source="seeker.email", read_only=True)

    class Meta:
        model = Inquiry
        fields = [
            "id",
            "property",
            "property_slug",
            "inquiry_type",
            "message",
            "preferred_start",
            "preferred_end",
            "status",
            "provider_response",
            "seeker_name",
            "seeker_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "property",
            "property_slug",
            "status",
            "provider_response",
            "seeker_name",
            "seeker_email",
            "created_at",
            "updated_at",
        ]

    def get_seeker_name(self, obj):
        return obj.seeker.get_full_name() or obj.seeker.username

    def validate(self, attrs):
        inquiry_type = attrs.get("inquiry_type", getattr(self.instance, "inquiry_type", "inquiry"))
        start = attrs.get("preferred_start")
        end = attrs.get("preferred_end")
        if inquiry_type == "viewing" and not start:
            raise serializers.ValidationError(
                {"preferred_start": "A viewing request needs a preferred start time."}
            )
        if start and end and end <= start:
            raise serializers.ValidationError(
                {"preferred_end": "The preferred end must be after the start."}
            )
        return attrs


class InquiryStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Inquiry
        fields = ["status", "provider_response"]


class PropertyOfferSerializer(serializers.ModelSerializer):
    property_slug = serializers.CharField(source="property.slug", read_only=True)
    seeker_name = serializers.SerializerMethodField(read_only=True)
    seeker_email = serializers.EmailField(source="seeker.email", read_only=True)

    class Meta:
        model = PropertyOffer
        fields = [
            "id",
            "property",
            "property_slug",
            "offer_type",
            "amount",
            "currency",
            "message",
            "expires_at",
            "status",
            "provider_response",
            "seeker_name",
            "seeker_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "property",
            "property_slug",
            "status",
            "provider_response",
            "seeker_name",
            "seeker_email",
            "created_at",
            "updated_at",
        ]

    def get_seeker_name(self, obj):
        return obj.seeker.get_full_name() or obj.seeker.username

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("The offer amount must be greater than zero.")
        return value

    def validate_expires_at(self, value):
        if value and value <= timezone.now():
            raise serializers.ValidationError("The offer expiry must be in the future.")
        return value


class PropertyOfferStatusSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=(("accepted", "Accepted"), ("rejected", "Rejected")))

    class Meta:
        model = PropertyOffer
        fields = ["status", "provider_response"]

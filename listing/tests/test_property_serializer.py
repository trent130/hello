from django.test import TestCase
from user.models import CustomUser
from ..models import Notification, Property, PropertyFeature, Image

# from rest_framework.test import APITestCase
from ..serializers import ImageSerializer, PropertySerializer
from django.test.client import RequestFactory
from django.core.files.uploadedfile import SimpleUploadedFile
import struct
import zlib


class PropertySerializerTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="owner", email="owner@gmail.com", password="password"
        )
        self.property = Property.objects.create(
            title="House 1",
            description="A great house",
            city="Nairobi",
            address="123 Main St",
            price=500000,
            created_by=self.user,
        )
        self.image = Image.objects.create(
            image="image.png", image_alt="image alt", property=self.property
        )

        PropertyFeature.objects.create(property=self.property, feature_name="pool", feature_value=5)

    def test_serializer_fields(self):
        serializer = PropertySerializer(instance=self.property)
        data = serializer.data
        expected_fields = {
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
        }
        self.assertEqual(set(data.keys()), expected_fields)

    def test_create_property(self):
        data = {
            "title": "new place",
            "description": "new description",
            "price": 300000,
            "city": "Nairobi",
            "address": "456 Elm St",
            "features": [{"feature_name": "pool", "feature_value": 1}],
            "images": [],
        }
        serializer = PropertySerializer(data=data)
        self.assertTrue(serializer.is_valid())
        property_instance = serializer.save()
        self.assertEqual(property_instance.title, "new place")
        self.assertEqual(property_instance.features.count(), 1)
        self.assertEqual(property_instance.images.count(), 0)

    def test_invalid_create_data(self):
        invalid_data = {
            "title": "",
            "description": "description",
            "price": 200000,
            "city": "Nairobi",
            "address": "789 Oak St",
            "features": [],
            "images": [],
        }
        serializer = PropertySerializer(data=invalid_data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("title", serializer.errors)

    def test_image_upload_rejects_oversized_files(self):
        upload = SimpleUploadedFile(
            "oversized.png",
            b"0" * (10 * 1024 * 1024 + 1),
            content_type="image/png",
        )
        serializer = ImageSerializer(data={"image": upload, "image_alt": "Oversized image"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("image", serializer.errors)

    def test_property_serializer_rejects_non_positive_prices(self):
        serializer = PropertySerializer(
            data={
                "title": "Invalid place",
                "description": "An invalid place",
                "price": 0,
                "city": "Nairobi",
                "address": "Unknown",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("price", serializer.errors)


class PropertyUpdateTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = CustomUser.objects.create_user(
            username="updater", email="updater@gmail.com", password="password"
        )
        self.property = Property.objects.create(
            title="old title",
            description="old description",
            city="nakuru",
            address="123, westside",
            price=4000000,
            created_by=self.user,
        )
        PropertyFeature.objects.create(
            property=self.property, feature_name="old feature", feature_value=1
        )
        Image.objects.create(property=self.property, image_alt="old image", image="old image url")

    def test_update_property(self):
        updated_data = {
            "slug": self.property.slug,
            "title": "new title",
            "description": "new description",
            "price": 5000000,
            "city": "nairobi",
            "address": "124, westside",
            "features": [{"feature_name": "updated pool", "feature_value": 2}],
            "images": [],
        }

        serializer = PropertySerializer(self.property, data=updated_data)

        self.assertTrue(serializer.is_valid())
        updated_instance = serializer.save()

        self.assertEqual(updated_instance.title, "new title")
        self.assertEqual(updated_instance.description, "new description")
        self.assertEqual(updated_instance.price, 5000000)

        self.assertEqual(updated_instance.features.count(), 1)
        self.assertEqual(updated_instance.images.count(), 0)

        feature = updated_instance.features.first()
        self.assertEqual(feature.feature_name, "updated pool")

    def test_invalid_update_data(self):
        invalid_data = {
            "title": "",
            "description": "invalid description",
            "price": "invalid price",
            "features": [{"feature_name": "pool", "feature_value": 1}],
            "images": [{"image_alt": "image update", "image": "image_url_update_invalid"}],
        }

        serializer = PropertySerializer(data=invalid_data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("price", serializer.errors)
        self.assertIn("title", serializer.errors)


def png_header(width, height):
    """A minimal PNG signature + IHDR chunk declaring the given dimensions."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    chunk += struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk


class ImageValidationTest(TestCase):
    def test_image_upload_rejects_decompression_bombs(self):
        upload = SimpleUploadedFile(
            "bomb.png",
            png_header(20000, 20000),
            content_type="image/png",
        )
        serializer = ImageSerializer(data={"image": upload, "image_alt": "Bomb image"})

        self.assertFalse(serializer.is_valid())
        self.assertIn("image", serializer.errors)


class PropertyUpdateConsistencyTest(TestCase):
    def test_update_only_persists_fields_that_changed(self):
        property_instance = Property.objects.create(
            title="Original title",
            description="Original description",
            city="Nairobi",
            address="Westlands",
            price=500000,
        )
        stale_instance = Property.objects.get(pk=property_instance.pk)
        Property.objects.filter(pk=property_instance.pk).update(title="Changed elsewhere")

        serializer = PropertySerializer(
            stale_instance,
            data={"description": "New description"},
            partial=True,
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        property_instance.refresh_from_db()
        self.assertEqual(property_instance.title, "Changed elsewhere")
        self.assertEqual(property_instance.description, "New description")

    def test_notification_has_a_user_read_index(self):
        indexed_fields = {tuple(index.fields) for index in Notification._meta.indexes}

        self.assertIn(("user", "is_read", "received_at"), indexed_fields)

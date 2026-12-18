from django.test import TestCase
from user.models import CustomUser
from ..models import Property, PropertyFeature, Image

# from rest_framework.test import APITestCase


class CustomUserTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="username", email="email@gmail.com", password="password"
        )

    def test_user_creation(self):
        self.assertEqual(self.user.email, "email@gmail.com")
        self.assertNotEqual(self.user.password, "password")  # Password should be hashed
        self.assertEqual(self.user.username, "username")


class PropertyTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="username", email="example@gmail.com", password="password"
        )
        self.property = Property.objects.create(
            title="test name",
            description="test description",
            city="location",
            status="available",
            address="test address",
            price=100000,
            stock=1,
        )
        self.image = Image.objects.create(
            image="path/to/image.png",
            image_alt="test image alt",
            property=self.property,
        )

    def test_property_creation(self):
        self.assertEqual(self.property.title, "test name")
        self.assertEqual(self.property.status, "available")

    def test_str(self):
        self.assertEqual(str(self.property), "test name")


class PropertyFeatureTest(TestCase):
    def setUp(self):
        self.property = Property.objects.create(
            title="test name",
            description="test description",
            city="location",
            address="test address",
            price=100000,
        )
        self.feature = PropertyFeature.objects.create(
            property=self.property, feature_value=1, feature_name="feature 1"
        )

    def test_feature_creation(self):
        self.assertEqual(self.feature.feature_name, "feature 1")
        self.assertEqual(self.feature.feature_value, 1)

    def test_str(self):
        self.assertEqual(str(self.feature), "feature 1")


# class property_feature_test(TestCase):
#     def setUp(self):
#         self.user = CustomUser.objects.create(
#             email = 'example@gmail.com',
#             password = 'password',
#             username='username',
#         )

#         self.image = Image.objects.create(
#             image = 'image.png',
#             image_alt = 'test image alt'
#         )

#         self.property = Property.objects.create(
#             title ='test name',
#             description = 'test description',
#             city = 'location',
#             status = 'available',
#             image = self.image,
#             landlord = self.user,
#         )

#         self.features = PropertyFeature.objects.create(
#             property = self.property,
#             property_name = 'test name',
#             property_value = '3'
#         )

#     def feature_addition_test(self):
#         self.assertEqual(self.features.property.title, 'test name')
#         self.assertEqual(self.features.proprty_name, 'test name')
#         self.assertEqual(self.property.property_value, '3')

#     def feature_str_test(self):
#         self.assertEqual(self.features.property_name, 'test name')

from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
import uuid
from phonenumber_field.modelfields import PhoneNumberField


class CustomUserManager(BaseUserManager):
    @classmethod
    def normalize_email(cls, email):
        """Lowercase the whole address: one mailbox maps to one account."""
        return super().normalize_email(email).lower()

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("email must be set")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    USER_TYPES = (
        ("customer", "customer"),
        ("agent", "agent"),
        ("proplord", "property_lord"),
        ("landlord", "landlord"),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=50, unique=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    user_type = models.CharField(max_length=20, choices=USER_TYPES, default="customer")
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_pending_type_change = models.BooleanField(default=False)
    PROVIDER_STATUS_CHOICES = (
        ("none", "None"),
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )
    provider_status = models.CharField(
        max_length=20, choices=PROVIDER_STATUS_CHOICES, default="none"
    )
    requested_provider_type = models.CharField(max_length=20, choices=USER_TYPES, blank=True)
    date_joined = models.DateTimeField(auto_now_add=True)

    objects = CustomUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "first_name"]

    @property
    def can_manage_listings(self):
        return self.is_staff or (
            self.user_type in {"agent", "proplord", "landlord"}
            and self.provider_status == "approved"
        )

    def __str__(self):
        return self.email

    def get_full_name(self):
        return " ".join(part for part in (self.first_name, self.last_name) if part).strip()

    def get_short_name(self):
        return self.first_name or self.username


class ProviderApplication(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )
    PROVIDER_TYPES = (
        ("agent", "Agent"),
        ("landlord", "Landlord"),
    )

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="provider_applications"
    )
    requested_type = models.CharField(max_length=20, choices=PROVIDER_TYPES)
    organization_name = models.CharField(max_length=120, blank=True)
    phone_number = PhoneNumberField(blank=True, null=True)
    message = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    review_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_provider_applications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["user", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="pending"),
                name="unique_pending_provider_application",
            ),
        ]


class RevokedAccessToken(models.Model):
    """Access-token jtis revoked before their natural expiry (logout).

    Stored in the database so revocation survives a cache flush; the cache is
    only a fast path in front of this table.
    """

    jti = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "revoked access token"

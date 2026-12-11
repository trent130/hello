from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from .models import CustomUser, Owner, Client, Agent, ProviderApplication


class CustomUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = "__all__"


class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ("email", "username", "first_name", "last_name")


class CustomUserAdmin(UserAdmin):
    model = CustomUser
    form = CustomUserChangeForm
    add_form = CustomUserCreationForm
    list_display = ("first_name", "last_name", "email", "username", "user_type")
    list_filter = (
        "user_type",
        "date_joined",
    )
    search_fields = ("first_name", "last_name", "username", "email")
    ordering = ("-date_joined",)
    readonly_fields = ("last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("email", "username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name")}),
        (
            "Provider",
            {
                "fields": (
                    "user_type",
                    "provider_status",
                    "requested_provider_type",
                    "is_pending_type_change",
                )
            },
        ),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "username",
                    "first_name",
                    "last_name",
                    "password1",
                    "password2",
                ),
            },
        ),
    )


class OwnerAdmin(admin.ModelAdmin):
    list_display = ("owner", "phone_number", "properties")
    list_filter = ("owner", "phone_number")
    search_fields = ("owner", "phone_number")
    ordering = ("-owner",)


class ClientAdmin(admin.ModelAdmin):
    list_display = ("customer", "dob", "phone_number", "has_paid")
    list_filter = ("customer__username", "phone_number")
    ordering = ("-customer__username",)


class AgentAdmin(admin.ModelAdmin):
    list_display = ("agent", "dob", "is_available", "phone_number")
    list_filter = ("agent__username", "phone_number")
    ordering = ("-agent__username",)


class ProviderApplicationAdmin(admin.ModelAdmin):
    list_display = ("user", "requested_type", "status", "created_at", "reviewed_at")
    list_filter = ("requested_type", "status")
    search_fields = ("user__email", "user__username", "organization_name")
    ordering = ("-created_at",)


admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(Client, ClientAdmin)
admin.site.register(Owner, OwnerAdmin)
admin.site.register(Agent, AgentAdmin)
admin.site.register(ProviderApplication, ProviderApplicationAdmin)

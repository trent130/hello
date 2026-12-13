from django.urls import path
from . import views

urlpatterns = [
    path("register/", views.UserRegistrationView.as_view(), name="register"),
    path("login/", views.UserLoginView.as_view(), name="login"),
    path("api/v1/auth/register/", views.UserRegistrationView.as_view(), name="api-auth-register"),
    path("api/v1/auth/login/", views.UserLoginView.as_view(), name="api-auth-login"),
    path("api/v1/auth/refresh/", views.CookieTokenRefreshView.as_view(), name="api-auth-refresh"),
    path("api/v1/auth/me/", views.auth_me, name="api-auth-me"),
    path(
        "api/v1/auth/password/reset/",
        views.PasswordResetRequestView.as_view(),
        name="api-auth-password-reset",
    ),
    path(
        "api/v1/auth/password/reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="api-auth-password-reset-confirm",
    ),
    path(
        "api/v1/auth/password/change/",
        views.PasswordChangeView.as_view(),
        name="api-auth-password-change",
    ),
    path("logout/", views.logout_view, name="logout"),
    path(
        "api/v1/provider/applications/",
        views.ProviderApplicationCreateView.as_view(),
        name="api-provider-applications",
    ),
    path(
        "api/v1/provider/applications/<int:pk>/review/",
        views.ProviderApplicationReviewView.as_view(),
        name="api-provider-application-review",
    ),
    path("get_csrf_token/", views.get_csrf_token, name="get_csrf_token"),
    path(
        "check_authentication/",
        views.check_authentification,
        name="check_authentification",
    ),
]

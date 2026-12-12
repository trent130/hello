from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from core.views import health
from order.urls import retired as retired_order
from user.views import deprecated_token_endpoint

urlpatterns = [
    path("health/", health, name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("admin/", admin.site.urls),
    path("", include("listing.urls")),
    path("api/token/", deprecated_token_endpoint, name="deprecated_token_obtain_pair"),
    path("api/token/refresh/", deprecated_token_endpoint, name="deprecated_token_refresh"),
    path("order/", include("order.urls")),
    # Bare prefix: APPEND_SLASH would 301 GET and 500 POST without this.
    path("order", retired_order),
    path("payment/", include("payment.urls")),
    path("user/", include("user.urls")),
    # path('frontend/', include("frontend.urls")),
]

if settings.DEBUG and not settings.USE_S3:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

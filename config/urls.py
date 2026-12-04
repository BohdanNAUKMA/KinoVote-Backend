"""Головна конфігурація URL-адрес проєкту KinoVote."""

from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenRefreshView

from core.views import CustomTokenObtainPairView

urlpatterns = [
    path('admin/', admin.site.urls),
    # JWT-автентифікація (вхід за username або email)
    path(
        'api/token/',
        CustomTokenObtainPairView.as_view(),
        name='token_obtain_pair',
    ),
    path(
        'api/token/refresh/',
        TokenRefreshView.as_view(),
        name='token_refresh',
    ),
    # Реєстрація та health-check
    path('api/', include('core.urls')),
]

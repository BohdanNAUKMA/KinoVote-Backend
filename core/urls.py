"""Маршрути API застосунку core."""

from django.urls import path

from .views import (
    HealthCheckView,
    RegisterView,
    TMDBRecommendationsView,
    TMDBSearchView,
    TMDBTrendingView,
)

urlpatterns = [
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('health/', HealthCheckView.as_view(), name='health'),
    path('tmdb/search/', TMDBSearchView.as_view(), name='tmdb-search'),
    path('tmdb/trending/', TMDBTrendingView.as_view(), name='tmdb-trending'),
    path(
        'tmdb/recommendations/',
        TMDBRecommendationsView.as_view(),
        name='tmdb-recommendations',
    ),
]
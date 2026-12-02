"""Маршрути API застосунку core."""

from django.urls import path

from .views import (
    HealthCheckView,
    RegisterView,
    RoomMoviePoolDetailView,
    RoomMoviePoolView,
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
    path(
        'rooms/<int:room_id>/movies/',
        RoomMoviePoolView.as_view(),
        name='room-movie-pool',
    ),
    path(
        'rooms/<int:room_id>/movies/<int:pool_id>/',
        RoomMoviePoolDetailView.as_view(),
        name='room-movie-pool-detail',
    ),
]
"""Маршрути API застосунку core."""

from django.urls import path

from .views import (
    CurrentUserView,
    HealthCheckView,
    RegisterView,
    RoomDetailView,
    RoomJoinView,
    RoomListCreateView,
    RoomMarkMovieWatchedView,
    RoomMoviePoolDetailView,
    RoomMoviePoolView,
    RoomMovieVoteView,
    RoomParticipantDeleteView,
    RoomRecommendationsView,
    RoomWatchedMoviesView,
    TMDBRecommendationsView,
    TMDBSearchView,
    TMDBTrendingView,
)

urlpatterns = [
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('auth/me/', CurrentUserView.as_view(), name='auth-me'),
    path('health/', HealthCheckView.as_view(), name='health'),
    path('tmdb/search/', TMDBSearchView.as_view(), name='tmdb-search'),
    path('tmdb/trending/', TMDBTrendingView.as_view(), name='tmdb-trending'),
    path(
        'tmdb/recommendations/',
        TMDBRecommendationsView.as_view(),
        name='tmdb-recommendations',
    ),
    path('rooms/', RoomListCreateView.as_view(), name='room-list-create'),
    path('rooms/join/', RoomJoinView.as_view(), name='room-join'),
    path(
        'rooms/<int:room_id>/',
        RoomDetailView.as_view(),
        name='room-detail',
    ),
    path(
        'rooms/<int:room_id>/participants/<int:user_id>/',
        RoomParticipantDeleteView.as_view(),
        name='room-participant-delete',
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
    path(
        'rooms/<int:room_id>/movies/<int:pool_id>/vote/',
        RoomMovieVoteView.as_view(),
        name='room-movie-vote',
    ),
    path(
        'rooms/<int:room_id>/movies/<int:pool_id>/watch/',
        RoomMarkMovieWatchedView.as_view(),
        name='room-movie-watch',
    ),
    path(
        'rooms/<int:room_id>/watched/',
        RoomWatchedMoviesView.as_view(),
        name='room-watched-movies',
    ),
    path(
        'rooms/<int:room_id>/recommendations/',
        RoomRecommendationsView.as_view(),
        name='room-recommendations',
    ),
]
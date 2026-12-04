"""В'юхи API KinoVote."""

from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import (
    Movie,
    Room,
    RoomMember,
    RoomMoviePool,
    Vote,
    WatchedMovie,
)
from .serializers import (
    AddPoolMovieSerializer,
    EmailOrUsernameTokenObtainPairSerializer,
    RegisterSerializer,
    RoomMoviePoolSerializer,
    UserProfileSerializer,
    VoteInputSerializer,
    WatchedMovieSerializer,
)
from .tmdb import (
    TMDBServiceError,
    get_movie_details,
    get_recommendations,
    get_trending_movies,
    search_movies,
)


def _get_room_for_member(room_id: int, user) -> Room:
    """Повертає кімнату, якщо користувач є її учасником, власником або суперадміном."""
    room = get_object_or_404(Room, pk=room_id)
    is_member = (
        user.is_staff
        or room.owner_id == user.id
        or RoomMember.objects.filter(room=room, user=user).exists()
    )
    if not is_member:
        raise PermissionDenied('Ви не є учасником цієї кімнати.')
    return room


def _is_room_admin(room: Room, user) -> bool:
    """Перевіряє права адміністратора кімнати або суперадміна."""
    return (
        user.is_staff
        or room.owner_id == user.id
        or RoomMember.objects.filter(
            room=room,
            user=user,
            role=RoomMember.Role.ADMIN,
        ).exists()
    )


class HealthCheckView(APIView):
    """Перевірка доступності сервісу."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def get(self, request):
        return Response(
            {'status': 'ok', 'service': 'KinoVote API'},
            status=status.HTTP_200_OK,
        )


class RegisterView(generics.CreateAPIView):
    """Реєстрація нового користувача."""

    serializer_class = RegisterSerializer
    authentication_classes = ()
    permission_classes = (AllowAny,)


class CustomTokenObtainPairView(TokenObtainPairView):
    """Отримання пари JWT-токенів за username або email."""

    serializer_class = EmailOrUsernameTokenObtainPairSerializer


class CurrentUserView(generics.RetrieveAPIView):
    """Профіль поточного автентифікованого користувача."""

    serializer_class = UserProfileSerializer
    permission_classes = (IsAuthenticated,)

    def get_object(self):
        return self.request.user


class TMDBSearchView(APIView):
    """Пошук фільмів у TMDB за параметром ?q=..."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def get(self, request):
        query = request.query_params.get('q', '').strip()
        if not query:
            return Response(
                {'detail': 'Query parameter "q" is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            results = search_movies(query)
        except TMDBServiceError as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({'results': results}, status=status.HTTP_200_OK)


class TMDBTrendingView(APIView):
    """Популярні фільми тижня для каталогу."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def get(self, request):
        try:
            results = get_trending_movies()
        except TMDBServiceError as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({'results': results}, status=status.HTTP_200_OK)


class TMDBRecommendationsView(APIView):
    """Рекомендації фільмів із виключенням переглянутих (?exclude_ids=1,2)."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def get(self, request):
        raw_ids = request.query_params.get('exclude_ids', '')
        exclude_ids = {
            int(item)
            for item in raw_ids.split(',')
            if item.strip().isdigit()
        }

        try:
            results = get_recommendations(exclude_tmdb_ids=exclude_ids)
        except TMDBServiceError as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({'results': results}, status=status.HTTP_200_OK)


class RoomMoviePoolView(APIView):
    """Список фільмів у пулі кімнати та додавання нового кандидата."""

    permission_classes = (IsAuthenticated,)

    def get(self, request, room_id: int):
        room = _get_room_for_member(room_id, request.user)
        queryset = (
            RoomMoviePool.objects.filter(room=room)
            .select_related('movie', 'added_by')
            .prefetch_related('votes')
        )
        serializer = RoomMoviePoolSerializer(
            queryset,
            many=True,
            context={'request': request},
        )
        sorted_data = sorted(
            serializer.data,
            key=lambda item: (item['average_score'], item['votes_count']),
            reverse=True,
        )
        return Response(sorted_data, status=status.HTTP_200_OK)

    def post(self, request, room_id: int):
        room = _get_room_for_member(room_id, request.user)
        input_serializer = AddPoolMovieSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        tmdb_id = input_serializer.validated_data['tmdb_id']

        movie = Movie.objects.filter(tmdb_id=tmdb_id).first()
        if not movie:
            try:
                details = get_movie_details(tmdb_id)
            except TMDBServiceError as exc:
                return Response(
                    {'detail': str(exc)},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            movie, _ = Movie.objects.get_or_create(
                tmdb_id=tmdb_id,
                defaults={
                    'title': details['title'],
                    'poster_url': details['poster_url'],
                    'overview': details['overview'],
                    'release_year': details['release_year'],
                    'genres': details['genres'],
                    'rating': details['rating'],
                    'trailer_url': details['trailer_url'],
                },
            )

        if RoomMoviePool.objects.filter(room=room, movie=movie).exists():
            return Response(
                {'detail': 'Цей фільм уже додано до пулу кімнати.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pool_entry = RoomMoviePool.objects.create(
            room=room,
            movie=movie,
            added_by=request.user,
        )
        pool_entry = (
            RoomMoviePool.objects.select_related('movie', 'added_by')
            .prefetch_related('votes')
            .get(pk=pool_entry.pk)
        )
        output_serializer = RoomMoviePoolSerializer(
            pool_entry,
            context={'request': request},
        )
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class RoomMoviePoolDetailView(APIView):
    """Видалення фільму з пулу кімнати."""

    permission_classes = (IsAuthenticated,)

    def delete(self, request, room_id: int, pool_id: int):
        room = _get_room_for_member(room_id, request.user)
        pool_entry = get_object_or_404(RoomMoviePool, pk=pool_id, room=room)

        if (
            pool_entry.added_by_id != request.user.id
            and not _is_room_admin(room, request.user)
        ):
            raise PermissionDenied(
                'Видалити фільм може лише його автор або адмін кімнати.'
            )

        pool_entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoomMovieVoteView(APIView):
    """Виставлення або оновлення оцінки (1–5) для фільму з пулу."""

    permission_classes = (IsAuthenticated,)

    def post(self, request, room_id: int, pool_id: int):
        room = _get_room_for_member(room_id, request.user)
        if room.status != Room.Status.VOTING:
            return Response(
                {'detail': 'Голосування в цій кімнаті зараз не активне.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pool_entry = get_object_or_404(RoomMoviePool, pk=pool_id, room=room)
        vote_serializer = VoteInputSerializer(data=request.data)
        vote_serializer.is_valid(raise_exception=True)

        Vote.objects.update_or_create(
            pool_entry=pool_entry,
            user=request.user,
            defaults={'score': vote_serializer.validated_data['score']},
        )

        refreshed_entry = (
            RoomMoviePool.objects.select_related('movie', 'added_by')
            .prefetch_related('votes')
            .get(pk=pool_entry.pk)
        )
        output_serializer = RoomMoviePoolSerializer(
            refreshed_entry,
            context={'request': request},
        )
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class RoomWatchedMoviesView(APIView):
    """Історія переглянутих фільмів у кімнаті."""

    permission_classes = (IsAuthenticated,)

    def get(self, request, room_id: int):
        room = _get_room_for_member(room_id, request.user)
        queryset = WatchedMovie.objects.filter(room=room).select_related('movie')
        serializer = WatchedMovieSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class RoomMarkMovieWatchedView(APIView):
    """Фіксація переможця: переносить фільм у «Переглянуто» та прибирає з пулу."""

    permission_classes = (IsAuthenticated,)

    def post(self, request, room_id: int, pool_id: int):
        room = _get_room_for_member(room_id, request.user)
        pool_entry = get_object_or_404(
            RoomMoviePool.objects.select_related('movie'),
            pk=pool_id,
            room=room,
        )

        watched_entry, _ = WatchedMovie.objects.get_or_create(
            room=room,
            movie=pool_entry.movie,
        )
        pool_entry.delete()

        serializer = WatchedMovieSerializer(watched_entry)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class RoomRecommendationsView(APIView):
    """Персональні рекомендації для кімнати з виключенням переглянутих і пулу."""

    permission_classes = (IsAuthenticated,)

    def get(self, request, room_id: int):
        room = _get_room_for_member(room_id, request.user)
        watched_ids = set(
            WatchedMovie.objects.filter(room=room).values_list(
                'movie__tmdb_id',
                flat=True,
            )
        )
        pool_ids = set(
            RoomMoviePool.objects.filter(room=room).values_list(
                'movie__tmdb_id',
                flat=True,
            )
        )

        try:
            results = get_recommendations(
                exclude_tmdb_ids=watched_ids | pool_ids
            )
        except TMDBServiceError as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({'results': results}, status=status.HTTP_200_OK)
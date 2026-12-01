"""В'юхи API KinoVote."""

from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RegisterSerializer
from .tmdb import (
    TMDBServiceError,
    get_recommendations,
    get_trending_movies,
    search_movies,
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
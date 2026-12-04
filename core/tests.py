"""Автотести API KinoVote."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Movie, Room, RoomMember, RoomMoviePool, WatchedMovie

User = get_user_model()

TEST_PASSWORD = 'Str0ng-Passw0rd!'


class HealthCheckTests(APITestCase):
    """Тести ендпоінта /api/health/."""

    def test_health_returns_ok(self):
        response = self.client.get(reverse('health'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(),
            {'status': 'ok', 'service': 'KinoVote API'},
        )


class RegisterTests(APITestCase):
    """Тести реєстрації користувача."""

    def setUp(self):
        self.url = reverse('register')

    def get_payload(self, **overrides):
        payload = {
            'username': 'alice',
            'email': 'alice@example.com',
            'password': TEST_PASSWORD,
            'password2': TEST_PASSWORD,
        }
        payload.update(overrides)
        return payload

    def test_register_creates_user(self):
        response = self.client.post(self.url, self.get_payload())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['username'], 'alice')
        self.assertNotIn('password', response.data)
        user = User.objects.get(username='alice')
        self.assertTrue(user.check_password(TEST_PASSWORD))

    def test_register_rejects_mismatched_passwords(self):
        payload = self.get_payload(password2='An0ther-Passw0rd!')

        response = self.client.post(self.url, payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password2', response.data)
        self.assertFalse(User.objects.filter(username='alice').exists())

    def test_register_rejects_duplicate_email(self):
        User.objects.create_user(
            username='bob',
            email='alice@example.com',
            password=TEST_PASSWORD,
        )

        response = self.client.post(self.url, self.get_payload())

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)


class JWTTokenTests(APITestCase):
    """Тести отримання та оновлення JWT-токенів."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password=TEST_PASSWORD,
        )

    def test_obtain_token_pair(self):
        response = self.client.post(
            reverse('token_obtain_pair'),
            {'username': 'alice', 'password': TEST_PASSWORD},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_obtain_token_with_wrong_password(self):
        response = self.client.post(
            reverse('token_obtain_pair'),
            {'username': 'alice', 'password': 'wrong-password'},
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_token(self):
        tokens = self.client.post(
            reverse('token_obtain_pair'),
            {'username': 'alice', 'password': TEST_PASSWORD},
        ).data

        response = self.client.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)


class TMDBAndVotingAPITests(APITestCase):
    """Автотести інтеграції TMDB, пулу фільмів, голосування та переглянутого."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username='owner_user',
            email='owner@example.com',
            password=TEST_PASSWORD,
        )
        self.member = User.objects.create_user(
            username='member_user',
            email='member@example.com',
            password=TEST_PASSWORD,
        )
        self.outsider = User.objects.create_user(
            username='outsider_user',
            email='outsider@example.com',
            password=TEST_PASSWORD,
        )

        self.room = Room.objects.create(
            name='Кіновечір п’ятниці',
            owner=self.owner,
            status=Room.Status.VOTING,
        )
        RoomMember.objects.create(
            room=self.room,
            user=self.owner,
            role=RoomMember.Role.ADMIN,
        )
        RoomMember.objects.create(
            room=self.room,
            user=self.member,
            role=RoomMember.Role.MEMBER,
        )

    @patch('core.views.search_movies')
    def test_tmdb_search_validation_and_results(self, mock_search):
        url = reverse('tmdb-search')

        empty_response = self.client.get(url)
        self.assertEqual(empty_response.status_code, status.HTTP_400_BAD_REQUEST)

        mock_search.return_value = [
            {'tmdb_id': 693134, 'title': 'Дюна: Частина друга'}
        ]
        response = self.client.get(url, {'q': 'Дюна'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['tmdb_id'], 693134)

    @patch('core.views.get_movie_details')
    def test_add_movie_to_pool_and_reject_duplicate(self, mock_details):
        mock_details.return_value = {
            'tmdb_id': 693134,
            'title': 'Дюна: Частина друга',
            'poster_url': 'https://image.tmdb.org/t/p/w500/poster.jpg',
            'overview': 'Продовження історії Пола Атріда.',
            'release_year': 2024,
            'genres': ['Фантастика', 'Пригоди'],
            'rating': 8.3,
            'trailer_url': 'https://www.youtube.com/watch?v=test123',
        }

        self.client.force_authenticate(user=self.member)
        url = reverse('room-movie-pool', kwargs={'room_id': self.room.id})

        first = self.client.post(url, {'tmdb_id': 693134}, format='json')
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(first.data['movie']['title'], 'Дюна: Частина друга')

        duplicate = self.client.post(url, {'tmdb_id': 693134}, format='json')
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)

    def test_voting_flow_and_status_check(self):
        movie = Movie.objects.create(
            tmdb_id=157336,
            title='Інтерстеллар',
            release_year=2014,
            genres=['Фантастика'],
            rating=8.6,
        )
        pool_entry = RoomMoviePool.objects.create(
            room=self.room,
            movie=movie,
            added_by=self.owner,
        )
        vote_url = reverse(
            'room-movie-vote',
            kwargs={'room_id': self.room.id, 'pool_id': pool_entry.id},
        )

        # Коли голосування на паузі — оцінки не приймаються
        self.room.status = Room.Status.WAITING
        self.room.save(update_fields=['status'])
        self.client.force_authenticate(user=self.owner)
        paused_resp = self.client.post(vote_url, {'score': 5}, format='json')
        self.assertEqual(paused_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Активне голосування: два учасники ставлять 5 і 3 -> середній бал 4.0
        self.room.status = Room.Status.VOTING
        self.room.save(update_fields=['status'])
        self.client.post(vote_url, {'score': 5}, format='json')

        self.client.force_authenticate(user=self.member)
        second_resp = self.client.post(vote_url, {'score': 3}, format='json')
        self.assertEqual(second_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(second_resp.data['average_score'], 4.0)
        self.assertEqual(second_resp.data['votes_count'], 2)
        self.assertEqual(second_resp.data['user_score'], 3)

    @patch('core.views.get_recommendations')
    def test_mark_watched_moves_movie_and_excludes_from_recommendations(
        self, mock_recommendations
    ):
        movie = Movie.objects.create(
            tmdb_id=550,
            title='Бійцівський клуб',
            release_year=1999,
            genres=['Драма'],
            rating=8.4,
        )
        pool_entry = RoomMoviePool.objects.create(
            room=self.room,
            movie=movie,
            added_by=self.owner,
        )

        self.client.force_authenticate(user=self.owner)
        watch_url = reverse(
            'room-movie-watch',
            kwargs={'room_id': self.room.id, 'pool_id': pool_entry.id},
        )
        watch_resp = self.client.post(watch_url)
        self.assertEqual(watch_resp.status_code, status.HTTP_201_CREATED)
        self.assertFalse(RoomMoviePool.objects.filter(pk=pool_entry.id).exists())
        self.assertTrue(
            WatchedMovie.objects.filter(room=self.room, movie=movie).exists()
        )

        mock_recommendations.return_value = []
        rec_url = reverse(
            'room-recommendations', kwargs={'room_id': self.room.id}
        )
        rec_resp = self.client.get(rec_url)
        self.assertEqual(rec_resp.status_code, status.HTTP_200_OK)
        mock_recommendations.assert_called_once_with(exclude_tmdb_ids={550})

    def test_outsider_cannot_access_private_room_pool(self):
        self.client.force_authenticate(user=self.outsider)
        url = reverse('room-movie-pool', kwargs={'room_id': self.room.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
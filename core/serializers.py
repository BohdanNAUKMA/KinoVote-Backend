"""Серіалізатори API KinoVote."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import (
    Movie,
    Room,
    RoomMember,
    RoomMoviePool,
    WatchedMovie,
)

User = get_user_model()


class UserProfileSerializer(serializers.ModelSerializer):
    """Профіль поточного користувача у форматі, зручному для фронтенду."""

    # Псевдоніми полів, які очікує фронтенд
    name = serializers.CharField(source='username', read_only=True)
    isSuperAdmin = serializers.BooleanField(source='is_staff', read_only=True)

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'name',
            'email',
            'is_staff',
            'isSuperAdmin',
        )
        read_only_fields = fields


class EmailOrUsernameTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Видача JWT-токенів з входом як за username, так і за email."""

    def validate(self, attrs):
        login = attrs.get(self.username_field, '')
        # Якщо передано email і немає користувача з таким username,
        # шукаємо користувача за email та підставляємо його username
        if (
            '@' in login
            and not User.objects.filter(
                **{User.USERNAME_FIELD: login}
            ).exists()
        ):
            user = User.objects.filter(email__iexact=login).first()
            if user is not None:
                attrs[self.username_field] = user.get_username()
        return super().validate(attrs)


class RegisterSerializer(serializers.ModelSerializer):
    """Реєстрація нового користувача з перевіркою пароля."""

    email = serializers.EmailField(
        required=True,
        validators=[
            UniqueValidator(
                queryset=User.objects.all(),
                lookup='iexact',
                message='A user with this email already exists.',
            ),
        ],
    )
    password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )
    password2 = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'},
    )

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'password', 'password2')
        read_only_fields = ('id',)

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError(
                {'password2': 'Passwords do not match.'}
            )
        candidate = User(
            username=attrs.get('username'),
            email=attrs.get('email'),
        )
        validate_password(attrs['password'], user=candidate)
        return attrs

    def create(self, validated_data):
        validated_data.pop('password2')
        return User.objects.create_user(**validated_data)


class RoomSerializer(serializers.ModelSerializer):
    """Кімната у форматі, який очікує фронтенд."""

    code = serializers.CharField(source='invite_code', read_only=True)
    isVotingActive = serializers.SerializerMethodField()
    hostEmail = serializers.EmailField(source='owner.email', read_only=True)
    movies = serializers.SerializerMethodField()
    participants = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = (
            'id',
            'name',
            'code',
            'invite_code',
            'status',
            'isVotingActive',
            'hostEmail',
            'movies',
            'participants',
        )
        read_only_fields = fields

    def get_isVotingActive(self, obj):
        return obj.status == Room.Status.VOTING

    def get_movies(self, obj):
        # Фільми кімнати завантажуються окремим ендпоінтом пулу
        return []

    def get_participants(self, obj):
        # members.all() використовує prefetch_related('members__user'),
        # якщо його виконано у в'юсі
        return [
            {
                'id': member.user.id,
                'name': member.user.username,
                'email': member.user.email,
                'isHost': (
                    member.role == RoomMember.Role.ADMIN
                    or member.user_id == obj.owner_id
                ),
            }
            for member in obj.members.all()
        ]


class RoomCreateSerializer(serializers.Serializer):
    """Валідація даних для створення кімнати."""

    name = serializers.CharField(max_length=100)


class RoomJoinSerializer(serializers.Serializer):
    """Валідація інвайт-коду для входу в кімнату."""

    code = serializers.CharField(max_length=50)


class RoomStatusUpdateSerializer(serializers.Serializer):
    """Валідація зміни статусу голосування кімнати."""

    isVotingActive = serializers.BooleanField(required=False)
    status = serializers.ChoiceField(
        choices=Room.Status.choices,
        required=False,
    )

    def validate(self, attrs):
        if 'isVotingActive' not in attrs and 'status' not in attrs:
            raise serializers.ValidationError(
                'Передайте поле "isVotingActive" або "status".'
            )
        return attrs

    def get_new_status(self):
        """Повертає новий статус кімнати; явний status має пріоритет."""
        data = self.validated_data
        if 'status' in data:
            return data['status']
        if data['isVotingActive']:
            return Room.Status.VOTING
        return Room.Status.WAITING


class MovieSerializer(serializers.ModelSerializer):
    """Дані фільму, збереженого з TMDB."""

    class Meta:
        model = Movie
        fields = (
            'id',
            'tmdb_id',
            'title',
            'poster_url',
            'overview',
            'release_year',
            'genres',
            'rating',
            'trailer_url',
        )


class RoomMoviePoolSerializer(serializers.ModelSerializer):
    """Елемент пулу кандидатів кімнати з підрахунком голосів."""

    movie = MovieSerializer(read_only=True)
    added_by = serializers.CharField(
        source='added_by.username',
        read_only=True,
        default=None,
    )
    average_score = serializers.SerializerMethodField()
    votes_count = serializers.SerializerMethodField()
    user_score = serializers.SerializerMethodField()

    class Meta:
        model = RoomMoviePool
        fields = (
            'id',
            'movie',
            'added_by',
            'added_at',
            'average_score',
            'votes_count',
            'user_score',
        )

    def get_average_score(self, obj):
        votes = list(obj.votes.all())
        if not votes:
            return 0.0
        return round(sum(vote.score for vote in votes) / len(votes), 2)

    def get_votes_count(self, obj):
        return len(obj.votes.all())

    def get_user_score(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        for vote in obj.votes.all():
            if vote.user_id == request.user.id:
                return vote.score
        return None


class AddPoolMovieSerializer(serializers.Serializer):
    """Валідація TMDB ID при додаванні фільму в пул кімнати."""

    tmdb_id = serializers.IntegerField(min_value=1)


class VoteInputSerializer(serializers.Serializer):
    """Валідація оцінки від 1 до 5."""

    score = serializers.IntegerField(min_value=1, max_value=5)


class WatchedMovieSerializer(serializers.ModelSerializer):
    """Переглянутий фільм в історії кімнати."""

    movie = MovieSerializer(read_only=True)

    class Meta:
        model = WatchedMovie
        fields = ('id', 'movie', 'watched_at')
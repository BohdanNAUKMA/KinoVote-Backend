"""Сервіс для роботи з The Movie Database (TMDB) API."""

import requests
from django.conf import settings

TMDB_BASE_URL = 'https://api.themoviedb.org/3'
TMDB_IMAGE_BASE_URL = 'https://image.tmdb.org/t/p/w500'

GENRES_MAP = {
    28: 'Бойовик',
    12: 'Пригоди',
    16: 'Анімація',
    35: 'Комедія',
    80: 'Кримінал',
    99: 'Документальний',
    18: 'Драма',
    10751: 'Сімейний',
    14: 'Фентезі',
    36: 'Історичний',
    27: 'Жахи',
    10402: 'Музика',
    9648: 'Детектив',
    10749: 'Мелодрама',
    878: 'Фантастика',
    10770: 'Телефільм',
    53: 'Трилер',
    10752: 'Військовий',
    37: 'Вестерн',
}


class TMDBServiceError(Exception):
    """Помилка під час звернення до TMDB API."""


def _tmdb_get(endpoint: str, params: dict | None = None) -> dict:
    """Виконує GET-запит до TMDB API."""
    api_key = getattr(settings, 'TMDB_API_KEY', '').strip()
    if not api_key:
        raise TMDBServiceError('TMDB_API_KEY is not configured in .env.')

    query_params = {'api_key': api_key, 'language': 'uk-UA'}
    if params:
        query_params.update(params)

    try:
        response = requests.get(
            f'{TMDB_BASE_URL}{endpoint}',
            params=query_params,
            timeout=8,
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise TMDBServiceError(f'TMDB API request failed: {exc}') from exc


def _format_movie_item(raw: dict) -> dict:
    """Форматує словник фільму з TMDB під поля моделі Movie."""
    if 'genres' in raw and isinstance(raw['genres'], list):
        genres = [g.get('name') for g in raw['genres'] if g.get('name')]
    else:
        genres = [
            GENRES_MAP[gid]
            for gid in raw.get('genre_ids', [])
            if gid in GENRES_MAP
        ]

    release_date = raw.get('release_date') or ''
    poster_path = raw.get('poster_path')
    vote_avg = raw.get('vote_average')

    return {
        'tmdb_id': raw.get('id'),
        'title': raw.get('title') or raw.get('original_title') or 'Без назви',
        'poster_url': f'{TMDB_IMAGE_BASE_URL}{poster_path}' if poster_path else '',
        'overview': raw.get('overview') or '',
        'release_year': int(release_date[:4]) if len(release_date) >= 4 else None,
        'genres': genres,
        'rating': round(float(vote_avg), 1) if vote_avg is not None else None,
        'trailer_url': '',
    }


def _extract_trailer_url(videos_data: dict) -> str:
    """Знаходить посилання на офіційний YouTube-трейлер."""
    results = videos_data.get('results', [])
    for video in results:
        if video.get('site') == 'YouTube' and video.get('type') == 'Trailer':
            key = video.get('key')
            if key:
                return f'https://www.youtube.com/watch?v={key}'
    for video in results:
        if video.get('site') == 'YouTube' and video.get('key'):
            return f"https://www.youtube.com/watch?v={video['key']}"
    return ''


def search_movies(query: str, limit: int = 8) -> list[dict]:
    """Пошук фільмів за назвою."""
    cleaned = query.strip()
    if not cleaned:
        return []

    data = _tmdb_get(
        '/search/movie',
        {'query': cleaned, 'include_adult': 'false'},
    )
    return [_format_movie_item(item) for item in data.get('results', [])[:limit]]


def get_trending_movies(limit: int = 8) -> list[dict]:
    """Популярні фільми тижня для вітрини каталогу."""
    data = _tmdb_get('/trending/movie/week')
    return [_format_movie_item(item) for item in data.get('results', [])[:limit]]


def get_recommendations(
    exclude_tmdb_ids: set[int] | None = None,
    limit: int = 6,
) -> list[dict]:
    """Рекомендації фільмів із виключенням уже переглянутих."""
    excluded = exclude_tmdb_ids or set()
    data = _tmdb_get('/movie/top_rated', {'page': 1})
    movies = [_format_movie_item(item) for item in data.get('results', [])]
    return [m for m in movies if m['tmdb_id'] not in excluded][:limit]


def get_movie_details(tmdb_id: int) -> dict:
    """Повна інформація про фільм разом із посиланням на трейлер."""
    data = _tmdb_get(f'/movie/{tmdb_id}', {'append_to_response': 'videos'})
    movie_data = _format_movie_item(data)
    movie_data['trailer_url'] = _extract_trailer_url(data.get('videos', {}))
    return movie_data
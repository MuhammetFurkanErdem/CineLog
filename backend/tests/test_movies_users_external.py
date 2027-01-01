"""Offline tests for movies, users, external APIs, health, and security headers."""
import httpx

from config import Settings
from models import ActivityComment, ActivityLike
from schemas import MovieRecommendation


class _FakeHTTPResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


def test_health_and_security_headers(client):
    """/health 200 dönmeli ve güvenlik başlıkları Google OAuth uyumlu olmalıdır."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "healthy"}
    assert resp.headers["Cross-Origin-Opener-Policy"] == "same-origin-allow-popups"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Cross-Origin-Embedder-Policy" not in resp.headers


def test_movie_add_upsert_update_and_delete_with_likes_and_comments(
    client, db_session, create_user, auth_headers
):
    """Film ekleme/upsert/güncelleme ve beğeni+yorum almış filmi FK IntegrityError (500) olmadan silme."""
    alice = create_user(username="alice", email="alice@example.com")
    bob = create_user(username="bob", email="bob@example.com")

    # 1. Yeni film ekle
    add_resp = client.post(
        "/api/movies/add",
        json={
            "tmdb_id": 27205,
            "title": "Inception",
            "poster_path": "/inception.jpg",
            "release_date": "2010-07-16",
            "overview": "Dream heist",
            "kisisel_puan": 8.5,
            "kisisel_yorum": "İlk izlenim",
            "izlendi": True,
        },
        headers=auth_headers(alice),
    )
    assert add_resp.status_code == 200
    film_id = add_resp.json()["id"]

    # 2. Aynı tmdb_id ile upsert -> aynı ID güncellenmeli
    upsert_resp = client.post(
        "/api/movies/add",
        json={
            "tmdb_id": 27205,
            "title": "Inception",
            "kisisel_puan": 9.5,
            "is_favorite": True,
            "izlendi": True,
        },
        headers=auth_headers(alice),
    )
    assert upsert_resp.status_code == 200
    assert upsert_resp.json()["id"] == film_id
    assert upsert_resp.json()["kisisel_puan"] == 9.5
    assert upsert_resp.json()["is_favorite"] is True

    # 3. PUT /{film_id} güncelleme
    upd_resp = client.put(
        f"/api/movies/{film_id}",
        json={"kisisel_yorum": "Başyapıt!"},
        headers=auth_headers(alice),
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["kisisel_yorum"] == "Başyapıt!"

    # 4. Filme beğeni ve yorum ekle (FK bağımlılığı oluştur)
    assert (
        client.post(
            f"/api/social/activity/{film_id}/like",
            headers=auth_headers(bob),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/social/activity/{film_id}/comment",
            json={"film_id": film_id, "content": "Katılıyorum!"},
            headers=auth_headers(bob),
        ).status_code
        == 200
    )

    assert db_session.query(ActivityLike).filter(ActivityLike.film_id == film_id).count() == 1
    assert db_session.query(ActivityComment).filter(ActivityComment.film_id == film_id).count() == 1

    # 5. Beğeni ve yorumlu filmi sil -> 200 (cascade delete sayesinde FK 500 hatası olmamalı)
    del_resp = client.delete(
        f"/api/movies/{film_id}",
        headers=auth_headers(alice),
    )
    assert del_resp.status_code == 200
    assert db_session.query(ActivityLike).filter(ActivityLike.film_id == film_id).count() == 0
    assert db_session.query(ActivityComment).filter(ActivityComment.film_id == film_id).count() == 0


def test_random_movie_recommendation_matches_schema(
    client, create_user, create_film, auth_headers, monkeypatch
):
    """/api/movies/recommend/random mock'lu TMDB yanıtıyla MovieRecommendation şemasına tam uymalıdır."""
    alice = create_user(username="alice", email="alice@example.com")
    create_film(
        alice,
        tmdb_id=27205,
        title="Inception",
        poster_path="/inception.jpg",
        release_date="2010-07-16",
        overview="Dreams within dreams",
        kisisel_puan=9.0,
    )

    fake_settings = Settings(
        environment="test",
        secret_key="pytest-offline-secret-key-do-not-use-in-prod",
        tmdb_api_key="fake-tmdb-api-key",
    )
    monkeypatch.setattr("routers.movies.get_settings", lambda: fake_settings)

    captured_timeouts = []

    class FakeTMDBClient:
        def __init__(self, *args, **kwargs):
            captured_timeouts.append(kwargs.get("timeout"))

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None):
            assert "/movie/27205/similar" in url
            return _FakeHTTPResponse(
                200,
                {
                    "results": [
                        {
                            "id": 157336,
                            "title": "Interstellar",
                            "poster_path": "/interstellar.jpg",
                            "release_date": "2014-11-05",
                            "overview": "Space exploration",
                            "vote_average": 8.4,
                        }
                    ]
                },
            )

    monkeypatch.setattr("routers.movies.httpx.AsyncClient", FakeTMDBClient)

    resp = client.get("/api/movies/recommend/random", headers=auth_headers(alice))
    assert resp.status_code == 200
    assert captured_timeouts == [10.0]

    # Pydantic şema doğrulaması
    validated = MovieRecommendation.model_validate(resp.json())
    assert validated.source_film.id == 27205
    assert validated.source_film.title == "Inception"
    assert validated.recommended_film.id == 157336
    assert validated.recommended_film.title == "Interstellar"


def test_movies_tmdb_timeout_returns_504(client, monkeypatch):
    """TMDB timeout durumunda 504 Gateway Timeout dönmelidir."""
    fake_settings = Settings(
        environment="test",
        secret_key="pytest-offline-secret-key-do-not-use-in-prod",
        tmdb_api_key="fake-tmdb-api-key",
    )
    monkeypatch.setattr("routers.movies.get_settings", lambda: fake_settings)

    class TimeoutClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None):
            raise httpx.TimeoutException("TMDB timed out")

    monkeypatch.setattr("routers.movies.httpx.AsyncClient", TimeoutClient)

    resp = client.get("/api/movies/popular")
    assert resp.status_code == 504


def test_user_me_stats_equals_user_id_stats(client, create_user, create_film, auth_headers):
    """/api/users/me/stats ve /api/users/{user_id}/stats birebir aynı sonucu döndürmelidir."""
    alice = create_user(username="alice", email="alice@example.com")
    create_film(alice, tmdb_id=101, title="Film 1", kisisel_puan=8.0, kisisel_yorum="Güzel", izlendi=True)
    create_film(alice, tmdb_id=102, title="Film 2", kisisel_puan=10.0, kisisel_yorum="", izlendi=True)

    me_stats = client.get("/api/users/me/stats", headers=auth_headers(alice))
    user_stats = client.get(f"/api/users/{alice.id}/stats")

    assert me_stats.status_code == 200
    assert user_stats.status_code == 200
    assert me_stats.json() == user_stats.json()
    assert me_stats.json()["total_movies"] == 2
    assert me_stats.json()["average_rating"] == 9.0
    assert me_stats.json()["total_reviews"] == 1


def test_user_search_films_route_order_regression(client, create_user):
    """Regresyon testi (route sırası): /api/users/search/films 422 değil 200 dönmelidir."""
    create_user(username="films_lover", email="filmslover@example.com")

    resp = client.get("/api/users/search/films")
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["username"] == "films_lover"


def test_external_anime_top_route_order_regression(client, monkeypatch):
    """Regresyon testi (route sırası): /api/external/anime/top 422 değil 200 dönmelidir."""

    class FakeJikanClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None):
            assert url == "https://api.jikan.moe/v4/top/anime"
            return _FakeHTTPResponse(
                200,
                {
                    "data": [
                        {
                            "mal_id": 5114,
                            "title": "Fullmetal Alchemist: Brotherhood",
                            "score": 9.1,
                        }
                    ]
                },
            )

    monkeypatch.setattr("routers.external.httpx.AsyncClient", FakeJikanClient)

    resp = client.get("/api/external/anime/top?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["mal_id"] == 5114


def test_config_cors_origins_includes_vercel_and_env_merge():
    """config.py canlı Vercel domainlerini içermeli, süresi dolmuş domaini içermemeli ve CORS_ORIGINS env değerlerini birleştirmelidir."""
    cfg = Settings(
        CORS_ORIGINS="https://custom.example.com, https://cinelog-beryl.vercel.app",
    )
    origins = cfg.cors_origins
    assert "https://cinelog-beryl.vercel.app" in origins
    assert "https://cinelog-furkan-erdems-projects.vercel.app" in origins
    assert "https://cinelog-git-main-furkan-erdems-projects.vercel.app" in origins
    assert "https://custom.example.com" in origins
    assert not any("furkanerdem.me" in origin for origin in origins)
    # Tekrarlanan adres iki kez eklenmemeli
    assert origins.count("https://cinelog-beryl.vercel.app") == 1


def test_ai_training_skips_network_in_test_environment(monkeypatch):
    """Test ortamında veya TMDB key yokken fetch_tmdb_movies_for_training ve ensure_model_trained ağ çağrısı yapmamalıdır."""
    import asyncio
    from routers import ai as ai_router

    def _forbid_network(*args, **kwargs):
        raise AssertionError("Network call must not happen in test environment")

    monkeypatch.setattr("routers.ai.httpx.AsyncClient", _forbid_network)
    movies = asyncio.run(ai_router.fetch_tmdb_movies_for_training(limit=10))
    assert movies == []
    assert asyncio.run(ai_router.ensure_model_trained()) is False


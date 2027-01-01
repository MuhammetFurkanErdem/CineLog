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


def test_ai_recommendations_skip_network_in_test_environment(
    client, create_user, auth_headers, monkeypatch
):
    """Test ortamında veya TMDB key yokken /api/ai/recommendations ağ çağrısı yapmamalıdır."""
    alice = create_user(username="alice", email="alice@example.com")

    def _forbid_network(*args, **kwargs):
        raise AssertionError("Network call must not happen in test environment")

    monkeypatch.setattr("routers.ai.httpx.AsyncClient", _forbid_network)
    resp = client.get(
        "/api/ai/recommendations/user/personalized",
        headers=auth_headers(alice),
    )
    assert resp.status_code == 200
    assert resp.json() == []


def test_public_endpoints_hide_email_and_private_watchlist(
    client, create_user, create_film, auth_headers
):
    """Public profil/arama e-posta sızdırmamalı ve başkasının özel watchlist'i dönmemelidir."""
    alice = create_user(username="alice_priv", email="secret_alice@example.com")
    bob = create_user(username="bob_priv", email="secret_bob@example.com")

    create_film(alice, tmdb_id=10, title="Watched Public", izlendi=True, is_watchlist=False)
    create_film(
        alice,
        tmdb_id=20,
        title="Secret Watchlist",
        izlendi=False,
        is_favorite=False,
        is_watchlist=True,
        kisisel_puan=None,
        kisisel_yorum=None,
    )

    # Public profil ve arama e-posta içermemeli
    pub_profile = client.get(f"/api/users/{alice.id}")
    assert pub_profile.status_code == 200
    assert "email" not in pub_profile.json()

    search_res = client.get("/api/users/search/alice_priv")
    assert search_res.status_code == 200
    assert "email" not in search_res.json()[0]

    # Kendi profili e-posta ve tüm filmleri görmeli
    me_res = client.get("/api/users/me", headers=auth_headers(alice))
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "secret_alice@example.com"

    own_films = client.get(f"/api/users/{alice.id}/films", headers=auth_headers(alice))
    assert len(own_films.json()) == 2

    # Yabancı kullanıcı sadece izlenenleri görmeli, watchlist sızmamalı
    stranger_films = client.get(f"/api/users/{alice.id}/films", headers=auth_headers(bob))
    assert stranger_films.status_code == 200
    assert [f["title"] for f in stranger_films.json()] == ["Watched Public"]


def test_profile_update_persists_display_name_bio_picture_and_30char_username(
    client, create_user, auth_headers
):
    """PUT /api/users/me display_name, bio, picture ve 30 karaktere kadar username saklamalıdır."""
    alice = create_user(username="alice_upd", email="alice_upd@example.com")
    long_username = "a" * 28

    resp = client.put(
        "/api/users/me",
        json={
            "username": long_username,
            "display_name": "Alice Cinephile",
            "bio": "Sci-fi & anime lover",
            "picture": "https://example.com/avatar.png",
        },
        headers=auth_headers(alice),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == long_username
    assert data["display_name"] == "Alice Cinephile"
    assert data["bio"] == "Sci-fi & anime lover"
    assert data["picture"] == "https://example.com/avatar.png"


def test_multi_media_persistence_cached_genres_and_utc_timestamps(
    client, create_user, auth_headers
):
    """Dizi ve anime Neon/DB'ye media_type ile kaydedilmeli, türler TMDB çağrısı olmadan sayılmalı ve tarih Z ile bitmelidir."""
    alice = create_user(username="multi_user", email="multi@example.com")

    # Film, dizi ve anime ekle (aynı numeric tmdb_id=100 bile media_type farklı olduğundan çakışmamalı!)
    for payload in [
        {
            "tmdb_id": 100,
            "media_type": "movie",
            "title": "Inception",
            "genres": ["Bilim-Kurgu", "Aksiyon"],
            "runtime_minutes": 148,
            "kisisel_puan": 9.0,
            "izlendi": True,
        },
        {
            "tmdb_id": 100,
            "media_type": "series",
            "title": "Breaking Bad",
            "genres": ["Drama", "Suç"],
            "runtime_minutes": 60,
            "kisisel_puan": 9.5,
            "izlendi": True,
        },
        {
            "tmdb_id": 100,
            "media_type": "anime",
            "title": "Naruto",
            "genres": ["Aksiyon", "Macera"],
            "runtime_minutes": 24,
            "izlendi": True,
        },
    ]:
        r = client.post("/api/movies/add", json=payload, headers=auth_headers(alice))
        assert r.status_code == 200
        assert r.json()["izlenme_tarihi"].endswith("Z")

    stats = client.get("/api/users/me/stats", headers=auth_headers(alice)).json()
    assert stats["total_movies"] == 1
    assert stats["total_series"] == 1
    assert stats["total_animes"] == 1
    assert stats["total_watch_time"] == 148 + 60 + 24

    # Önbellekli türler TMDB API key olmadan anında hesaplanmalı
    genres = client.get("/api/movies/my-genres", headers=auth_headers(alice))
    assert genres.status_code == 200
    genre_map = {g["name"]: g["count"] for g in genres.json()["genres"]}
    assert genre_map["Aksiyon"] == 2
    assert genre_map["Drama"] == 1

    # Feed gömülü like/comment sayaçlarını içermeli
    feed = client.get("/api/social/feed?source=me", headers=auth_headers(alice))
    assert feed.status_code == 200
    assert len(feed.json()) == 3
    assert "like_count" in feed.json()[0]
    assert "comment_count" in feed.json()[0]
    assert "is_liked_by_me" in feed.json()[0]


def test_reset_password_token_is_single_use(client, create_user, make_token):
    """Şifre değiştirildikten sonra aynı reset token tekrar kullanıldığında 400 dönmelidir."""
    user = create_user(username="reset_once", email="reset_once@example.com", password="OldPassword1")
    token = make_token(
        user.id,
        extra={"type": "reset_password", "pwh": user.password_hash[-12:]},
    )

    first = client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "NewPassword1"},
    )
    assert first.status_code == 200

    replay = client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "AnotherPass1"},
    )
    assert replay.status_code == 400


def test_external_anime_top_falls_back_to_anilist_when_jikan_fails(client, monkeypatch):
    """Jikan zaman aşımına uğradığında /api/external/anime/top otomatik olarak AniList'e dönmelidir."""
    from routers import external as ext_router

    ext_router._cache.clear()

    class FailingJikanClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None):
            raise httpx.TimeoutException("Jikan timed out")

    async def fake_anilist_list(search, limit):
        return [{"mal_id": 20, "title": "Naruto", "score": 8.0}]

    monkeypatch.setattr("routers.external.httpx.AsyncClient", FailingJikanClient)
    monkeypatch.setattr("routers.external._anilist_list", fake_anilist_list)

    resp = client.get("/api/external/anime/top?limit=5")
    assert resp.status_code == 200
    assert resp.json()[0]["title"] == "Naruto"


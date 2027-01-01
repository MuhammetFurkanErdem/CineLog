import asyncio
import json
import logging
import random
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
import httpx
from sqlalchemy.orm import Session, joinedload

from config import get_settings
from database import get_db
from dependencies.auth import get_current_user_id
from models import Film, _utc_now
from schemas import (
    FilmCreate,
    FilmResponse,
    FilmUpdate,
    MediaType,
    MovieRecommendation,
    TMDBMovieSearch,
    _serialize_utc,
)

logger = logging.getLogger(__name__)
router = APIRouter()

TMDB_TIMEOUT = 10.0


async def _tmdb_get(
    path: str,
    params: Optional[dict] = None,
    *,
    client: Optional[httpx.AsyncClient] = None,
    language: Optional[str] = "tr-TR",
) -> httpx.Response:
    """Ortak TMDB GET istemcisi (timeout=10s ve 504/502 hata yönetimi dahil)."""
    settings = get_settings()
    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    query_params = {"api_key": settings.tmdb_api_key}
    if language:
        query_params["language"] = language
    if params:
        query_params.update(params)

    url = f"{settings.tmdb_base_url}{path}"

    try:
        if client is not None:
            return await client.get(url, params=query_params)
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as local_client:
            return await local_client.get(url, params=query_params)
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="TMDB API isteği zaman aşımına uğradı",
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="TMDB API ile iletişim kurulamadı",
        )


def _serialize_genres(genres: Optional[list[str]]) -> Optional[str]:
    if not genres:
        return None
    cleaned = [g.strip() for g in genres if g and g.strip()]
    return json.dumps(cleaned, ensure_ascii=False) if cleaned else None


def _parse_genres(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(g).strip() for g in parsed if str(g).strip()]
    except json.JSONDecodeError:
        return [g.strip() for g in raw.split(",") if g.strip()]
    return []


@router.get("/search", response_model=List[TMDBMovieSearch])
async def search_movies(query: str, page: int = Query(1, ge=1, le=500)):
    """TMDB API'den film arar."""
    response = await _tmdb_get("/search/movie", {"query": query, "page": page})
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den film aranamadı",
        )
    return response.json().get("results", [])


@router.get("/popular", response_model=List[TMDBMovieSearch])
async def get_popular_movies(page: int = Query(1, ge=1, le=500)):
    """TMDB API'den popüler filmleri getirir."""
    response = await _tmdb_get("/movie/popular", {"page": page})
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den popüler filmler alınamadı",
        )
    return response.json().get("results", [])


@router.get("/trending", response_model=List[TMDBMovieSearch])
async def get_trending_movies():
    """TMDB API'den haftalık trend filmleri getirir."""
    response = await _tmdb_get("/trending/movie/week")
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den trend filmler alınamadı",
        )
    return response.json().get("results", [])


@router.get("/tmdb/{tmdb_id}/reviews")
async def get_movie_reviews(
    tmdb_id: int,
    media_type: MediaType = "movie",
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Belirli bir içerik için tüm kullanıcı incelemelerini getirir (e-posta gizli)."""
    films_with_reviews = (
        db.query(Film)
        .options(joinedload(Film.user))
        .filter(
            Film.tmdb_id == tmdb_id,
            Film.media_type == media_type,
            Film.kisisel_yorum.isnot(None),
            Film.kisisel_yorum != "",
        )
        .order_by(Film.izlenme_tarihi.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    reviews = []
    for film in films_with_reviews:
        if film.user:
            reviews.append(
                {
                    "id": film.id,
                    "user_id": film.user_id,
                    "tmdb_id": film.tmdb_id,
                    "media_type": film.media_type or "movie",
                    "title": film.title,
                    "kisisel_puan": film.kisisel_puan,
                    "kisisel_yorum": film.kisisel_yorum,
                    "izlenme_tarihi": _serialize_utc(film.izlenme_tarihi),
                    "user": {
                        "id": film.user.id,
                        "username": film.user.username,
                        "display_name": film.user.display_name,
                        "picture": film.user.picture,
                    },
                }
            )
    return reviews


@router.get("/tmdb/{tmdb_id}/similar", response_model=List[TMDBMovieSearch])
async def get_similar_movies(tmdb_id: int, limit: int = Query(10, ge=1, le=20)):
    """Belirli bir filme benzer / önerilen TMDB filmlerini döndürür."""
    rec_resp = await _tmdb_get(f"/movie/{tmdb_id}/recommendations", {"page": 1})
    results = rec_resp.json().get("results", []) if rec_resp.status_code == 200 else []
    if not results:
        sim_resp = await _tmdb_get(f"/movie/{tmdb_id}/similar", {"page": 1})
        results = sim_resp.json().get("results", []) if sim_resp.status_code == 200 else []
    return results[:limit]


@router.get("/tmdb/{tmdb_id}")
async def get_movie_details(tmdb_id: int):
    """
    TMDB API'den film detaylarını getirir (credits ve watch providers paralel olarak çekilir).
    """
    settings = get_settings()
    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            movie_response, credits_response, providers_response = await asyncio.gather(
                _tmdb_get(f"/movie/{tmdb_id}", client=client),
                _tmdb_get(f"/movie/{tmdb_id}/credits", client=client),
                _tmdb_get(f"/movie/{tmdb_id}/watch/providers", client=client, language=None),
            )
    except HTTPException:
        raise

    if movie_response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Film bulunamadı",
        )

    if movie_response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den film bilgisi alınamadı",
        )

    movie_data = movie_response.json()

    if credits_response.status_code == 200:
        credits_data = credits_response.json()
        movie_data["cast"] = credits_data.get("cast", [])[:12]
        movie_data["crew"] = credits_data.get("crew", [])

        directors = [
            crew for crew in movie_data["crew"] if crew.get("job") == "Director"
        ]
        movie_data["director"] = directors[0] if directors else None

    if providers_response.status_code == 200:
        providers_data = providers_response.json()
        tr_providers = providers_data.get("results", {}).get("TR", {})
        movie_data["watch_providers"] = {
            "link": tr_providers.get("link"),
            "flatrate": tr_providers.get("flatrate", []),
            "buy": tr_providers.get("buy", []),
            "rent": tr_providers.get("rent", []),
        }
    else:
        movie_data["watch_providers"] = {
            "link": None,
            "flatrate": [],
            "buy": [],
            "rent": [],
        }

    return movie_data


@router.post("/add", response_model=FilmResponse)
async def add_film_to_list(
    film_data: FilmCreate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının listesine film/dizi/anime ekler veya varsa günceller (upsert).
    """
    media_type = film_data.media_type or "movie"
    existing_film = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.media_type == media_type,
            Film.tmdb_id == film_data.tmdb_id,
        )
        .first()
    )

    if existing_film:
        was_watched = bool(existing_film.izlendi)
        update_data = film_data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            if key == "genres":
                serialized = _serialize_genres(value)
                if serialized is not None:
                    existing_film.genres = serialized
            elif key in ("kisisel_puan", "kisisel_yorum"):
                setattr(existing_film, key, value)
            elif value is not None:
                setattr(existing_film, key, value)

        if not was_watched and existing_film.izlendi:
            existing_film.izlenme_tarihi = _utc_now()

        db.commit()
        db.refresh(existing_film)
        return existing_film

    new_film = Film(
        user_id=user_id,
        media_type=media_type,
        tmdb_id=film_data.tmdb_id,
        title=film_data.title,
        poster_path=film_data.poster_path,
        release_date=film_data.release_date,
        overview=film_data.overview,
        genres=_serialize_genres(film_data.genres),
        runtime_minutes=film_data.runtime_minutes,
        kisisel_puan=film_data.kisisel_puan,
        kisisel_yorum=film_data.kisisel_yorum,
        izlendi=film_data.izlendi,
        is_favorite=film_data.is_favorite,
        is_watchlist=film_data.is_watchlist,
    )

    db.add(new_film)
    db.commit()
    db.refresh(new_film)

    return new_film


@router.get("/my-list", response_model=List[FilmResponse])
async def get_my_films(
    media_type: Optional[MediaType] = None,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcının kütüphanesini (film/dizi/anime) getirir."""
    query = db.query(Film).filter(Film.user_id == user_id)
    if media_type:
        query = query.filter(Film.media_type == media_type)
    return (
        query.order_by(Film.izlenme_tarihi.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/recommend/random", response_model=MovieRecommendation)
async def get_random_recommendation(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcının film listesinden rastgele bir film seçer ve TMDB'den benzer film önerir."""
    user_films = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.media_type == "movie")
        .all()
    )

    if not user_films:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listenizde film yok. Önce film ekleyin.",
        )

    source_film = random.choice(user_films)
    response = await _tmdb_get(f"/movie/{source_film.tmdb_id}/similar", {"page": 1})

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="TMDB API yanıt vermedi",
        )

    results = response.json().get("results", [])
    if not results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Benzer film bulunamadı",
        )

    recommendation = results[0]

    return MovieRecommendation(
        source_film=TMDBMovieSearch(
            id=source_film.tmdb_id,
            title=source_film.title,
            poster_path=source_film.poster_path,
            release_date=source_film.release_date,
            overview=source_film.overview,
            vote_average=source_film.kisisel_puan,
        ),
        recommended_film=TMDBMovieSearch(
            id=recommendation["id"],
            title=recommendation.get("title", ""),
            poster_path=recommendation.get("poster_path"),
            release_date=recommendation.get("release_date"),
            overview=recommendation.get("overview"),
            vote_average=recommendation.get("vote_average"),
        ),
    )


@router.get("/my-genres")
async def get_my_genre_stats(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının izlediği içeriklerin tür istatistiklerini döndürür.
    DB'de önbelleklenmiş türleri anında okur; yalnızca eski türsüz film kayıtlarını
    paralel TMDB sorgusuyla doldurup DB'ye kaydeder.
    """
    user_films = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.izlendi == True)
        .all()
    )

    if not user_films:
        return {"genres": [], "total": 0}

    genre_counts: dict[str, int] = {}
    missing_movies: list[Film] = []

    for film in user_films:
        parsed = _parse_genres(film.genres)
        if parsed:
            for g in parsed:
                genre_counts[g] = genre_counts.get(g, 0) + 1
        elif (film.media_type or "movie") == "movie":
            missing_movies.append(film)

    settings = get_settings()
    if missing_movies and settings.tmdb_api_key:
        semaphore = asyncio.Semaphore(6)

        async def _fetch_missing(film: Film, client: httpx.AsyncClient):
            async with semaphore:
                try:
                    resp = await client.get(
                        f"{settings.tmdb_base_url}/movie/{film.tmdb_id}",
                        params={
                            "api_key": settings.tmdb_api_key,
                            "language": "tr-TR",
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        names = [
                            g.get("name")
                            for g in data.get("genres", [])
                            if g.get("name")
                        ]
                        runtime = data.get("runtime")
                        return film, names, runtime
                except (httpx.TimeoutException, httpx.RequestError) as exc:
                    logger.warning(
                        "TMDB genre backfill failed for tmdb_id=%s: %s",
                        film.tmdb_id,
                        exc,
                    )
                return film, [], None

        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            backfilled = await asyncio.gather(
                *(_fetch_missing(f, client) for f in missing_movies[:25])
            )

        dirty = False
        for film, names, runtime in backfilled:
            if names:
                film.genres = _serialize_genres(names)
                dirty = True
                for name in names:
                    genre_counts[name] = genre_counts.get(name, 0) + 1
            if runtime and not film.runtime_minutes:
                film.runtime_minutes = int(runtime)
                dirty = True
        if dirty:
            db.commit()

    sorted_genres = sorted(
        [{"name": name, "count": count} for name, count in genre_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    return {
        "genres": sorted_genres[:8],
        "total": len(user_films),
    }


@router.put("/{film_id}", response_model=FilmResponse)
async def update_film(
    film_id: int,
    film_data: FilmUpdate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcının listesindeki bir kaydı günceller (null ile puan/yorum temizlenebilir)."""
    film = db.query(Film).filter(Film.id == film_id, Film.user_id == user_id).first()

    if not film:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Film bulunamadı",
        )

    was_watched = bool(film.izlendi)
    update_data = film_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if key == "genres":
            film.genres = _serialize_genres(value)
        else:
            setattr(film, key, value)

    if not was_watched and film.izlendi:
        film.izlenme_tarihi = _utc_now()

    db.commit()
    db.refresh(film)
    return film


@router.delete("/{film_id}")
async def delete_film(
    film_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcının listesinden bir kaydı siler."""
    film = db.query(Film).filter(Film.id == film_id, Film.user_id == user_id).first()

    if not film:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Film bulunamadı",
        )

    db.delete(film)
    db.commit()

    return {"message": "Film başarıyla silindi"}

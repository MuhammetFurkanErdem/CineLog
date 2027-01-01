import logging
import random
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from sqlalchemy.orm import Session, joinedload

from config import get_settings
from database import get_db
from dependencies.auth import get_current_user_id
from models import Film
from schemas import (
    FilmCreate,
    FilmResponse,
    FilmUpdate,
    MovieRecommendation,
    TMDBMovieSearch,
)

logger = logging.getLogger(__name__)
router = APIRouter()

TMDB_TIMEOUT = 10.0


@router.get("/search", response_model=List[TMDBMovieSearch])
async def search_movies(query: str, page: int = 1):
    """
    TMDB API'den film arar.
    """
    settings = get_settings()
    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(
                f"{settings.tmdb_base_url}/search/movie",
                params={
                    "api_key": settings.tmdb_api_key,
                    "query": query,
                    "page": page,
                    "language": "tr-TR",
                },
            )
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

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den film aranamadı",
        )

    data = response.json()
    return data.get("results", [])


@router.get("/popular", response_model=List[TMDBMovieSearch])
async def get_popular_movies(page: int = 1):
    """
    TMDB API'den popüler filmleri getirir.
    """
    settings = get_settings()
    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(
                f"{settings.tmdb_base_url}/movie/popular",
                params={
                    "api_key": settings.tmdb_api_key,
                    "page": page,
                    "language": "tr-TR",
                },
            )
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

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den popüler filmler alınamadı",
        )

    data = response.json()
    return data.get("results", [])


@router.get("/trending", response_model=List[TMDBMovieSearch])
async def get_trending_movies():
    """
    TMDB API'den haftalık trend filmleri getirir.
    """
    settings = get_settings()
    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(
                f"{settings.tmdb_base_url}/trending/movie/week",
                params={
                    "api_key": settings.tmdb_api_key,
                    "language": "tr-TR",
                },
            )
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

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API'den trend filmler alınamadı",
        )

    data = response.json()
    return data.get("results", [])


@router.get("/tmdb/{tmdb_id}/reviews")
async def get_movie_reviews(tmdb_id: int, db: Session = Depends(get_db)):
    """
    Belirli bir film için tüm kullanıcı incelemelerini getirir.
    TMDB ID'sine göre filmleri bulur ve kisisel_yorum alanı dolu olanları döndürür.
    """
    films_with_reviews = (
        db.query(Film)
        .options(joinedload(Film.user))
        .filter(
            Film.tmdb_id == tmdb_id,
            Film.kisisel_yorum.isnot(None),
            Film.kisisel_yorum != "",
        )
        .order_by(Film.izlenme_tarihi.desc())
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
                    "title": film.title,
                    "kisisel_puan": film.kisisel_puan,
                    "kisisel_yorum": film.kisisel_yorum,
                    "izlenme_tarihi": film.izlenme_tarihi,
                    "user": {
                        "id": film.user.id,
                        "username": film.user.username,
                        "email": film.user.email,
                        "picture": film.user.picture,
                    },
                }
            )

    return reviews


@router.get("/tmdb/{tmdb_id}")
async def get_movie_details(tmdb_id: int):
    """
    TMDB API'den film detaylarını getirir.
    Credits (cast, crew) ve watch providers dahil.
    """
    settings = get_settings()
    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            movie_response = await client.get(
                f"{settings.tmdb_base_url}/movie/{tmdb_id}",
                params={
                    "api_key": settings.tmdb_api_key,
                    "language": "tr-TR",
                },
            )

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

            # Credits (oyuncular ve ekip) bilgisini al
            credits_response = await client.get(
                f"{settings.tmdb_base_url}/movie/{tmdb_id}/credits",
                params={
                    "api_key": settings.tmdb_api_key,
                    "language": "tr-TR",
                },
            )

            # Watch providers (nerede izlenir) bilgisini al
            providers_response = await client.get(
                f"{settings.tmdb_base_url}/movie/{tmdb_id}/watch/providers",
                params={
                    "api_key": settings.tmdb_api_key,
                },
            )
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

    if credits_response.status_code == 200:
        credits_data = credits_response.json()
        movie_data["cast"] = credits_data.get("cast", [])[:10]
        movie_data["crew"] = credits_data.get("crew", [])

        directors = [
            crew for crew in movie_data["crew"] if crew.get("job") == "Director"
        ]
        movie_data["director"] = directors[0] if directors else None

    if providers_response.status_code == 200:
        providers_data = providers_response.json()
        tr_providers = providers_data.get("results", {}).get("TR", {})
        movie_data["watch_providers"] = {
            "flatrate": tr_providers.get("flatrate", []),
            "buy": tr_providers.get("buy", []),
            "rent": tr_providers.get("rent", []),
        }
    else:
        movie_data["watch_providers"] = {"flatrate": [], "buy": [], "rent": []}

    return movie_data


@router.post("/add", response_model=FilmResponse)
async def add_film_to_list(
    film_data: FilmCreate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının listesine film ekler veya varsa günceller (upsert).
    """
    existing_film = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.tmdb_id == film_data.tmdb_id)
        .first()
    )

    if existing_film:
        update_data = film_data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            if value is not None:
                setattr(existing_film, key, value)
        db.commit()
        db.refresh(existing_film)
        return existing_film

    new_film = Film(
        user_id=user_id,
        tmdb_id=film_data.tmdb_id,
        title=film_data.title,
        poster_path=film_data.poster_path,
        release_date=film_data.release_date,
        overview=film_data.overview,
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
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının film listesini getirir.
    """
    return db.query(Film).filter(Film.user_id == user_id).all()


@router.get("/recommend/random", response_model=MovieRecommendation)
async def get_random_recommendation(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının listesinden rastgele bir film seçer ve TMDB'den benzer film önerir.
    """
    settings = get_settings()
    user_films = db.query(Film).filter(Film.user_id == user_id).all()

    if not user_films:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listenizde film yok. Önce film ekleyin.",
        )

    source_film = random.choice(user_films)

    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            response = await client.get(
                f"{settings.tmdb_base_url}/movie/{source_film.tmdb_id}/similar",
                params={
                    "api_key": settings.tmdb_api_key,
                    "language": "tr-TR",
                    "page": 1,
                },
            )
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

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="TMDB API yanıt vermedi",
        )

    data = response.json()
    results = data.get("results", [])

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
    Kullanıcının izlediği filmlerin tür istatistiklerini döndürür.
    TMDB'den her filmin türünü çeker ve sayar.
    """
    settings = get_settings()
    user_films = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.izlendi == True)
        .all()
    )

    if not user_films:
        return {"genres": [], "total": 0}

    if not settings.tmdb_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TMDB API anahtarı yapılandırılmamış",
        )

    genre_counts: dict[str, int] = {}

    try:
        async with httpx.AsyncClient(timeout=TMDB_TIMEOUT) as client:
            for film in user_films:
                try:
                    response = await client.get(
                        f"{settings.tmdb_base_url}/movie/{film.tmdb_id}",
                        params={
                            "api_key": settings.tmdb_api_key,
                            "language": "tr-TR",
                        },
                    )
                    if response.status_code == 200:
                        movie_data = response.json()
                        for genre in movie_data.get("genres", []):
                            genre_name = genre.get("name")
                            if genre_name:
                                genre_counts[genre_name] = (
                                    genre_counts.get(genre_name, 0) + 1
                                )
                except (httpx.TimeoutException, httpx.RequestError) as exc:
                    logger.warning(
                        "TMDB genre lookup failed for tmdb_id=%s: %s",
                        film.tmdb_id,
                        exc,
                    )
                    continue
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

    sorted_genres = sorted(
        [{"name": name, "count": count} for name, count in genre_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    return {
        "genres": sorted_genres[:5],
        "total": len(user_films),
    }


@router.put("/{film_id}", response_model=FilmResponse)
async def update_film(
    film_id: int,
    film_data: FilmUpdate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının listesindeki bir filmi günceller.
    """
    film = db.query(Film).filter(Film.id == film_id, Film.user_id == user_id).first()

    if not film:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Film bulunamadı",
        )

    update_data = film_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(film, key, value)

    db.commit()
    db.refresh(film)

    return film


@router.delete("/{film_id}")
async def delete_film(
    film_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının listesinden bir filmi siler.
    """
    film = db.query(Film).filter(Film.id == film_id, Film.user_id == user_id).first()

    if not film:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Film bulunamadı",
        )

    db.delete(film)
    db.commit()

    return {"message": "Film başarıyla silindi"}

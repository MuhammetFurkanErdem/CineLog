"""
Movie Recommendation Router
Lightweight, real-time TMDB-powered personalized & similar movie recommendations
(zero heavy ML bundle overhead on Vercel Serverless).
"""
import asyncio
import logging
import time
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
from sqlalchemy.orm import Session

from config import get_settings
from database import get_db
from dependencies.auth import get_current_user_id
from models import Film

logger = logging.getLogger(__name__)
router = APIRouter()

_REC_CACHE_TTL = 600
_rec_cache: dict[str, tuple[float, list[dict]]] = {}


def _cache_get(key: str) -> list[dict] | None:
    entry = _rec_cache.get(key)
    if entry is None:
        return None
    expires_at, data = entry
    if time.monotonic() > expires_at:
        _rec_cache.pop(key, None)
        return None
    return data


def _cache_set(key: str, value: list[dict]) -> None:
    if len(_rec_cache) >= 100:
        _rec_cache.pop(next(iter(_rec_cache)), None)
    _rec_cache[key] = (time.monotonic() + _REC_CACHE_TTL, value)


async def _fetch_tmdb_list(client: httpx.AsyncClient, path: str, params: dict[str, Any] | None = None) -> list[dict]:
    settings = get_settings()
    if not settings.tmdb_api_key or settings.environment == "test":
        return []
    query = {"api_key": settings.tmdb_api_key, "language": "tr-TR", "page": 1}
    if params:
        query.update(params)
    try:
        resp = await client.get(f"{settings.tmdb_base_url}{path}", params=query)
        if resp.status_code == 200:
            return resp.json().get("results", [])
    except (httpx.TimeoutException, httpx.RequestError) as exc:
        logger.warning("TMDB recommendation request failed (%s): %s", path, exc)
    return []


@router.get("/recommendations/user/personalized", response_model=List[dict])
async def get_personalized_recommendations(
    limit: int = Query(12, ge=1, le=30),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının beğendiği / yüksek puanladığı filmlere dayanarak TMDB üzerinden
    kişiselleştirilmiş film önerileri üretir.
    """
    settings = get_settings()
    if not settings.tmdb_api_key or settings.environment == "test":
        return []

    user_films = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.media_type == "movie")
        .all()
    )
    watched_ids = {f.tmdb_id for f in user_films}

    seed_films = sorted(
        [
            f
            for f in user_films
            if (f.kisisel_puan is not None and f.kisisel_puan >= 7.0) or f.is_favorite or f.izlendi
        ],
        key=lambda f: (
            1 if f.is_favorite else 0,
            f.kisisel_puan or 0.0,
        ),
        reverse=True,
    )[:4]

    async with httpx.AsyncClient(timeout=10.0) as client:
        if not seed_films:
            popular = await _fetch_tmdb_list(client, "/movie/popular")
            return [
                {
                    "id": m["id"],
                    "title": m.get("title", ""),
                    "overview": m.get("overview", ""),
                    "poster_path": m.get("poster_path"),
                    "vote_average": m.get("vote_average", 0),
                    "release_date": m.get("release_date", ""),
                    "recommendation_score": float(m.get("vote_average") or 0),
                }
                for m in popular
                if m.get("id") not in watched_ids
            ][:limit]

        tasks = [
            _fetch_tmdb_list(client, f"/movie/{seed.tmdb_id}/recommendations")
            for seed in seed_films
        ]
        results_per_seed = await asyncio.gather(*tasks)

        scores: dict[int, float] = {}
        movie_by_id: dict[int, dict] = {}

        for seed, candidates in zip(seed_films, results_per_seed):
            weight = (seed.kisisel_puan / 10.0) if seed.kisisel_puan else (0.9 if seed.is_favorite else 0.7)
            for rank, movie in enumerate(candidates[:15]):
                mid = movie.get("id")
                if not mid or mid in watched_ids:
                    continue
                rank_bonus = max(0.2, 1.0 - rank * 0.05)
                scores[mid] = scores.get(mid, 0.0) + weight * rank_bonus
                movie_by_id[mid] = movie

        if not scores:
            popular = await _fetch_tmdb_list(client, "/movie/popular")
            for m in popular:
                mid = m.get("id")
                if mid and mid not in watched_ids:
                    scores[mid] = float(m.get("vote_average") or 0)
                    movie_by_id[mid] = m

    ranked_ids = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [
        {
            "id": mid,
            "title": movie_by_id[mid].get("title", ""),
            "overview": movie_by_id[mid].get("overview", ""),
            "poster_path": movie_by_id[mid].get("poster_path"),
            "vote_average": movie_by_id[mid].get("vote_average", 0),
            "release_date": movie_by_id[mid].get("release_date", ""),
            "recommendation_score": round(float(score), 3),
        }
        for mid, score in ranked_ids
    ]


@router.get("/recommendations/{movie_id}", response_model=List[dict])
async def get_movie_recommendations(
    movie_id: int,
    limit: int = Query(10, ge=1, le=20),
    user_id: int = Depends(get_current_user_id),
):
    """Belirli bir filme benzer filmleri TMDB üzerinden önerir."""
    cache_key = f"movie_rec:{movie_id}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    if not settings.tmdb_api_key or settings.environment == "test":
        return []

    async with httpx.AsyncClient(timeout=10.0) as client:
        candidates = await _fetch_tmdb_list(client, f"/movie/{movie_id}/recommendations")
        if not candidates:
            candidates = await _fetch_tmdb_list(client, f"/movie/{movie_id}/similar")

    formatted = [
        {
            "id": m["id"],
            "title": m.get("title", ""),
            "overview": m.get("overview", ""),
            "poster_path": m.get("poster_path"),
            "vote_average": m.get("vote_average", 0),
            "release_date": m.get("release_date", ""),
            "similarity_score": round(float(m.get("vote_average") or 0) / 10.0, 3),
        }
        for m in candidates[:limit]
    ]
    _cache_set(cache_key, formatted)
    return formatted


@router.post("/retrain")
async def retrain_model(user_id: int = Depends(get_current_user_id)):
    """Öneri önbelleğini temizler (TMDB öneri motoru gerçek zamanlı çalışır)."""
    _rec_cache.clear()
    return {
        "message": "Recommendation cache cleared",
        "engine": "tmdb-realtime",
    }

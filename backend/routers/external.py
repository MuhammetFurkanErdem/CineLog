"""
External APIs Router
Integration with TVMaze (TV Shows) and Jikan + AniList fallback (Anime) public APIs,
with in-memory TTL caching so client browsers never hit third-party timeouts directly.
"""
import asyncio
import logging
import re
import time
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
import httpx

logger = logging.getLogger(__name__)
router = APIRouter()

_CACHE_TTL_SECONDS = 600  # 10 minutes
_MAX_CACHE_ENTRIES = 200
_cache: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str) -> Optional[Any]:
    entry = _cache.get(key)
    if entry is None:
        return None
    expires_at, value = entry
    if time.monotonic() > expires_at:
        _cache.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any, ttl: int = _CACHE_TTL_SECONDS) -> None:
    if len(_cache) >= _MAX_CACHE_ENTRIES:
        oldest_key = next(iter(_cache))
        _cache.pop(oldest_key, None)
    _cache[key] = (time.monotonic() + ttl, value)


def _strip_html(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"<[^>]+>", "", text).strip()


# ==================== ANILIST GRAPHQL FALLBACK FOR ANIME ====================

_ANILIST_URL = "https://graphql.anilist.co"

_ANILIST_LIST_QUERY = """
query ($search: String, $perPage: Int, $sort: [MediaSort]) {
  Page(page: 1, perPage: $perPage) {
    media(type: ANIME, search: $search, isAdult: false, sort: $sort) {
      id
      idMal
      title { romaji english native }
      format
      episodes
      averageScore
      seasonYear
      status
      description(asHtml: false)
      genres
      coverImage { large extraLarge }
      studios(isMain: true) { nodes { id name } }
    }
  }
}
"""

_ANILIST_DETAIL_QUERY = """
query ($idMal: Int, $id: Int) {
  Media(type: ANIME, idMal: $idMal, id: $id) {
    id
    idMal
    title { romaji english native }
    format
    episodes
    duration
    status
    averageScore
    popularity
    season
    seasonYear
    source
    description(asHtml: false)
    genres
    coverImage { large extraLarge }
    trailer { id site }
    studios(isMain: true) { nodes { id name } }
    startDate { year month day }
    endDate { year month day }
    characters(sort: ROLE, perPage: 12) {
      edges {
        role
        node {
          id
          name { full }
          image { large medium }
        }
        voiceActors(language: JAPANESE, sort: RELEVANCE) {
          id
          name { full }
          languageV2
          image { large medium }
        }
      }
    }
  }
}
"""


def _normalize_anilist_item(media: dict) -> dict:
    title_obj = media.get("title") or {}
    cover = media.get("coverImage") or {}
    img_large = cover.get("extraLarge") or cover.get("large") or ""
    score = round(media["averageScore"] / 10.0, 2) if media.get("averageScore") else None
    trailer = media.get("trailer") or {}
    trailer_info = None
    if trailer.get("site") == "youtube" and trailer.get("id"):
        yt_id = trailer["id"]
        trailer_info = {
            "youtube_id": yt_id,
            "url": f"https://www.youtube.com/watch?v={yt_id}",
            "embed_url": f"https://www.youtube.com/embed/{yt_id}",
        }

    start = media.get("startDate") or {}
    aired_str = str(start.get("year") or media.get("seasonYear") or "")

    return {
        "mal_id": media.get("idMal") or media.get("id"),
        "title": title_obj.get("romaji") or title_obj.get("english") or "Unknown Anime",
        "title_english": title_obj.get("english"),
        "title_japanese": title_obj.get("native"),
        "type": media.get("format") or "TV",
        "episodes": media.get("episodes"),
        "status": media.get("status") or "",
        "aired": {"from": "", "to": "", "string": aired_str},
        "duration": f"{media['duration']} dk" if media.get("duration") else "",
        "rating": "",
        "score": score,
        "scored_by": 0,
        "rank": None,
        "popularity": media.get("popularity"),
        "synopsis": _strip_html(media.get("description")),
        "background": None,
        "season": media.get("season"),
        "year": media.get("seasonYear"),
        "source": media.get("source") or "",
        "studios": [
            {"mal_id": s.get("id"), "name": s.get("name")}
            for s in ((media.get("studios") or {}).get("nodes") or [])
        ],
        "genres": [
            {"mal_id": idx + 1, "name": g}
            for idx, g in enumerate(media.get("genres") or [])
        ],
        "themes": [],
        "demographics": [],
        "images": {
            "jpg": {"image_url": img_large, "large_image_url": img_large},
            "webp": {"image_url": img_large, "large_image_url": img_large},
        },
        "trailer": trailer_info,
    }


async def _anilist_list(search: Optional[str], limit: int) -> list[dict]:
    variables: dict[str, Any] = {
        "perPage": limit,
        "sort": ["SEARCH_MATCH", "POPULARITY_DESC"] if search else ["POPULARITY_DESC"],
    }
    if search:
        variables["search"] = search
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            _ANILIST_URL,
            json={"query": _ANILIST_LIST_QUERY, "variables": variables},
        )
        if resp.status_code != 200:
            return []
        media_list = (
            resp.json().get("data", {}).get("Page", {}).get("media") or []
        )
        return [_normalize_anilist_item(m) for m in media_list]


async def _anilist_detail(anime_id: int) -> Optional[dict]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Önce MAL ID ile dene, bulunamazsa AniList ID ile dene
        for var_key in ("idMal", "id"):
            resp = await client.post(
                _ANILIST_URL,
                json={"query": _ANILIST_DETAIL_QUERY, "variables": {var_key: anime_id}},
            )
            if resp.status_code == 200:
                media = (resp.json().get("data") or {}).get("Media")
                if media:
                    info = _normalize_anilist_item(media)
                    characters = []
                    for edge in (media.get("characters") or {}).get("edges") or []:
                        node = edge.get("node") or {}
                        vas = edge.get("voiceActors") or []
                        characters.append(
                            {
                                "character": {
                                    "mal_id": node.get("id"),
                                    "name": (node.get("name") or {}).get("full", ""),
                                    "images": {
                                        "jpg": {
                                            "image_url": (node.get("image") or {}).get("large")
                                            or (node.get("image") or {}).get("medium")
                                            or ""
                                        }
                                    },
                                },
                                "role": (edge.get("role") or "MAIN").title(),
                                "voice_actors": [
                                    {
                                        "person": {
                                            "mal_id": va.get("id"),
                                            "name": (va.get("name") or {}).get("full", ""),
                                            "images": {
                                                "jpg": {
                                                    "image_url": (va.get("image") or {}).get("large")
                                                    or (va.get("image") or {}).get("medium")
                                                    or ""
                                                }
                                            },
                                        },
                                        "language": va.get("languageV2") or "Japanese",
                                    }
                                    for va in vas[:1]
                                ],
                            }
                        )
                    return {"info": info, "characters": characters, "staff": []}
    return None


# ==================== TV SHOWS (TVMAZE) ====================


@router.get("/tv/popular")
async def get_popular_tv_shows(limit: int = Query(24, ge=1, le=50)):
    """TVMaze üzerinden popüler dizileri döndürür (Discover Diziler sekmesi için)."""
    cache_key = f"tv:popular:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get("https://api.tvmaze.com/shows", params={"page": 0})
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail="TVMaze popüler dizileri alınamadı",
                )
            shows = response.json()
            ranked = sorted(
                shows,
                key=lambda s: (
                    (s.get("weight") or 0),
                    (s.get("rating") or {}).get("average") or 0,
                ),
                reverse=True,
            )[:limit]
            _cache_set(cache_key, ranked)
            return ranked
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="TVMaze API request timeout")
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Could not connect to TVMaze API")
    except HTTPException:
        raise


@router.get("/tv/search")
async def search_tv_shows(
    query: str = Query(..., min_length=1, description="TV show name to search")
):
    """Search TV shows using TVMaze API."""
    cleaned = query.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Query parameter cannot be empty")

    cache_key = f"tv:search:{cleaned.lower()}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                "https://api.tvmaze.com/search/shows",
                params={"q": cleaned},
            )
            if response.status_code == 404:
                return []
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"TVMaze API error: {response.text}",
                )
            data = response.json()
            _cache_set(cache_key, data)
            return data
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="TVMaze API request timeout")
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Could not connect to TVMaze API")
    except HTTPException:
        raise


@router.get("/tv/{show_id}")
async def get_tv_show_details(show_id: int):
    """Get detailed information about a TV show from TVMaze (embedded cast & episodes)."""
    cache_key = f"tv:detail:{show_id}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.get(
                f"https://api.tvmaze.com/shows/{show_id}",
                params={"embed[]": ["cast", "episodes"]},
            )
            if response.status_code == 404:
                raise HTTPException(status_code=404, detail="TV show not found")
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"TVMaze API error: {response.text}",
                )
            data = response.json()
            _cache_set(cache_key, data)
            return data
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="TVMaze API request timeout")
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Could not connect to TVMaze API")
    except HTTPException:
        raise


# ==================== ANIME (JIKAN + ANILIST FALLBACK) ====================


@router.get("/anime/search")
async def search_anime(
    query: str = Query(..., min_length=1, description="Anime title to search"),
    limit: int = Query(25, ge=1, le=50, description="Number of results to return"),
):
    """Search anime via Jikan API with automatic AniList fallback."""
    cleaned = query.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Query parameter cannot be empty")

    cache_key = f"anime:search:{cleaned.lower()}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(
                "https://api.jikan.moe/v4/anime",
                params={"q": cleaned, "limit": limit, "sfw": True},
            )
            if response.status_code == 200:
                data = response.json().get("data", [])
                _cache_set(cache_key, data)
                return data
            logger.warning("Jikan search returned %s, falling back to AniList", response.status_code)
    except (httpx.TimeoutException, httpx.RequestError) as exc:
        logger.warning("Jikan search failed (%s), falling back to AniList", exc)

    try:
        fallback_data = await _anilist_list(cleaned, limit)
        _cache_set(cache_key, fallback_data)
        return fallback_data
    except Exception as exc:
        logger.error("Both Jikan and AniList search failed: %s", exc)
        raise HTTPException(status_code=503, detail="Anime servisi şu an yanıt vermiyor")


@router.get("/anime/top")
async def get_top_anime(
    limit: int = Query(25, ge=1, le=50, description="Number of results to return"),
    filter_type: Optional[str] = Query(
        None,
        description="Filter by type: tv, movie, ova, special, ona, music, bypopularity",
    ),
):
    """Get top-rated/popular anime via Jikan API with automatic AniList fallback."""
    cache_key = f"anime:top:{limit}:{filter_type or 'default'}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            params: dict[str, Any] = {"limit": limit}
            if filter_type:
                params["filter"] = filter_type
            response = await client.get(
                "https://api.jikan.moe/v4/top/anime",
                params=params,
            )
            if response.status_code == 200:
                data = response.json().get("data", [])
                _cache_set(cache_key, data)
                return data
            logger.warning("Jikan top returned %s, falling back to AniList", response.status_code)
    except (httpx.TimeoutException, httpx.RequestError) as exc:
        logger.warning("Jikan top failed (%s), falling back to AniList", exc)

    try:
        fallback_data = await _anilist_list(None, limit)
        _cache_set(cache_key, fallback_data)
        return fallback_data
    except Exception as exc:
        logger.error("Both Jikan and AniList top failed: %s", exc)
        raise HTTPException(status_code=503, detail="Anime servisi şu an yanıt vermiyor")


@router.get("/anime/{anime_id}/full")
async def get_anime_full_details(anime_id: int):
    """Get full anime details + characters via Jikan API with AniList fallback."""
    cache_key = f"anime:full:{anime_id}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            info_resp, chars_resp = await asyncio.gather(
                client.get(f"https://api.jikan.moe/v4/anime/{anime_id}/full"),
                client.get(f"https://api.jikan.moe/v4/anime/{anime_id}/characters"),
                return_exceptions=True,
            )
            if (
                isinstance(info_resp, httpx.Response)
                and info_resp.status_code == 200
            ):
                info_data = info_resp.json().get("data") or {}
                characters_raw = (
                    chars_resp.json().get("data", [])
                    if isinstance(chars_resp, httpx.Response) and chars_resp.status_code == 200
                    else []
                )
                result = {
                    "info": info_data,
                    "characters": characters_raw[:12],
                    "staff": [],
                }
                _cache_set(cache_key, result)
                return result
    except Exception as exc:
        logger.warning("Jikan full detail failed for %d (%s), falling back to AniList", anime_id, exc)

    try:
        fallback = await _anilist_detail(anime_id)
        if fallback:
            _cache_set(cache_key, fallback)
            return fallback
    except Exception as exc:
        logger.error("AniList detail fallback failed for %d: %s", anime_id, exc)

    raise HTTPException(status_code=404, detail="Anime bulunamadı")


@router.get("/anime/{anime_id}")
async def get_anime_details(anime_id: int):
    """Get detailed information about a specific anime (Jikan + AniList fallback)."""
    full = await get_anime_full_details(anime_id)
    return full.get("info", {})

from datetime import datetime, timezone
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from database import get_db
from dependencies.auth import (
    get_current_user,
    get_current_user_id,
    get_optional_current_user_id,
)
from models import Film, Friendship, User
from schemas import (
    FilmResponse,
    UserPublicResponse,
    UserResponse,
    UserStats,
    UserUpdate,
)

router = APIRouter()

_MAX_DATA_IMAGE_LEN = 350_000  # ~260 KB base64 image limit
_DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=\s]+$")


def _is_accepted_friend(viewer_id: Optional[int], target_user_id: int, db: Session) -> bool:
    if viewer_id is None or viewer_id == target_user_id:
        return False
    return (
        db.query(Friendship.id)
        .filter(
            Friendship.user_id == viewer_id,
            Friendship.friend_id == target_user_id,
            Friendship.status == "accepted",
        )
        .first()
        is not None
    )


def _compute_user_stats(user_id: int, db: Session) -> dict:
    """Belirtilen kullanıcı için profil istatistiklerini SQL agregasyonuyla hesaplar."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    start_of_month = datetime(now.year, now.month, 1)
    start_of_year = datetime(now.year, 1, 1)

    default_runtime = case(
        (Film.media_type == "series", 45),
        (Film.media_type == "anime", 24),
        else_=120,
    )
    effective_runtime = func.coalesce(Film.runtime_minutes, default_runtime)

    row = (
        db.query(
            func.coalesce(
                func.sum(
                    case(
                        ((Film.izlendi == True) & (Film.media_type == "movie"), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("total_movies"),
            func.coalesce(
                func.sum(
                    case(
                        ((Film.izlendi == True) & (Film.media_type == "series"), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("total_series"),
            func.coalesce(
                func.sum(
                    case(
                        ((Film.izlendi == True) & (Film.media_type == "anime"), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("total_animes"),
            func.avg(Film.kisisel_puan).label("avg_rating"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Film.kisisel_yorum.isnot(None)) & (Film.kisisel_yorum != ""),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("total_reviews"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Film.izlendi == True)
                            & (Film.izlenme_tarihi >= start_of_month),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("movies_this_month"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Film.izlendi == True)
                            & (Film.izlenme_tarihi >= start_of_year),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("movies_this_year"),
            func.coalesce(
                func.sum(case((Film.izlendi == True, effective_runtime), else_=0)),
                0,
            ).label("total_watch_time"),
        )
        .filter(Film.user_id == user_id)
        .one()
    )

    total_movies = int(row.total_movies or 0)
    total_series = int(row.total_series or 0)
    total_animes = int(row.total_animes or 0)
    average_rating = round(float(row.avg_rating), 2) if row.avg_rating is not None else 0.0
    total_reviews = int(row.total_reviews or 0)
    movies_this_month = int(row.movies_this_month or 0)
    movies_this_year = int(row.movies_this_year or 0)
    total_watch_time = int(row.total_watch_time or 0)
    total_watch_hours = total_watch_time // 60

    total_followers = (
        db.query(func.count(Friendship.id))
        .filter(Friendship.friend_id == user_id, Friendship.status == "accepted")
        .scalar()
        or 0
    )

    total_following = (
        db.query(func.count(Friendship.id))
        .filter(Friendship.user_id == user_id, Friendship.status == "accepted")
        .scalar()
        or 0
    )

    # Tek merkezli rozet kuralları (Ana Sayfa, Profil ve İstatistikler birebir tutarlı)
    badges = []
    total_watched = total_movies + total_series + total_animes

    if total_movies >= 100:
        badges.append({"name": "🎬 Sinema Gurmesi", "rarity": "legendary"})
    elif total_movies >= 50:
        badges.append({"name": "🎬 Sinefil", "rarity": "rare"})
    elif total_movies >= 10:
        badges.append({"name": "🎬 Film Sever", "rarity": "common"})

    if total_series >= 50:
        badges.append({"name": "📺 Dizi Kralı", "rarity": "legendary"})
    elif total_series >= 20:
        badges.append({"name": "📺 Dizi Bağımlısı", "rarity": "rare"})
    elif total_series >= 5:
        badges.append({"name": "📺 Dizi Takipçisi", "rarity": "common"})

    if total_animes >= 50:
        badges.append({"name": "🎌 Otaku", "rarity": "legendary"})
    elif total_animes >= 20:
        badges.append({"name": "🎌 Anime Tutkunu", "rarity": "rare"})
    elif total_animes >= 5:
        badges.append({"name": "🎌 Anime Sever", "rarity": "common"})

    if total_reviews >= 50:
        badges.append({"name": "✍️ Eleştirmen", "rarity": "legendary"})
    elif total_reviews >= 20:
        badges.append({"name": "✍️ Yorum Yazarı", "rarity": "rare"})

    if average_rating and average_rating >= 8.5 and total_watched > 0:
        badges.append({"name": "⭐ İyi Gözlü", "rarity": "rare"})

    if total_watched >= 200:
        badges.append({"name": "🏆 Efsane İzleyici", "rarity": "legendary"})
    elif total_watched >= 100:
        badges.append({"name": "🌟 Süper İzleyici", "rarity": "rare"})
    elif total_watched >= 25:
        badges.append({"name": "👀 Aktif İzleyici", "rarity": "common"})
    elif total_watched == 0:
        badges.append({"name": "🌱 Yeni Üye", "rarity": "common"})

    return {
        "total_movies": total_movies,
        "total_series": total_series,
        "total_animes": total_animes,
        "average_rating": average_rating,
        "total_watch_time": total_watch_time,
        "total_reviews": total_reviews,
        "total_followers": int(total_followers),
        "total_following": int(total_following),
        "movies_this_month": movies_this_month,
        "movies_this_year": movies_this_year,
        "series_watching": 0,
        "series_completed": total_series,
        "total_watch_hours": total_watch_hours,
        "badges": badges,
    }


# ==================== STATIC / PREFIX ROUTES (BEFORE /{user_id}) ====================


@router.get("/me", response_model=UserResponse)
async def get_my_profile(current_user: User = Depends(get_current_user)):
    """Kullanıcının kendi profil bilgilerini (e-posta dahil) döndürür."""
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_my_profile(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Kullanıcının kendi profil bilgilerini (username, display_name, bio, picture) günceller."""
    if user_data.username is not None:
        username = user_data.username.lower().strip()
        if not username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kullanıcı adı boş olamaz",
            )

        if len(username) < 3 or len(username) > 30:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kullanıcı adı 3-30 karakter arası olmalıdır",
            )

        if not all(c.isalnum() or c == "_" for c in username):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kullanıcı adı sadece harf, rakam ve alt çizgi içerebilir",
            )

        existing_user = (
            db.query(User)
            .filter(User.username == username, User.id != current_user.id)
            .first()
        )
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bu kullanıcı adı zaten kullanılıyor",
            )

        current_user.username = username

    if "display_name" in user_data.model_fields_set:
        display_name = (user_data.display_name or "").strip()
        current_user.display_name = display_name[:80] if display_name else None

    if "bio" in user_data.model_fields_set:
        bio = (user_data.bio or "").strip()
        current_user.bio = bio[:500] if bio else None

    if "picture" in user_data.model_fields_set:
        pic = (user_data.picture or "").strip()
        if not pic:
            current_user.picture = None
        elif pic.startswith(("https://", "http://")):
            if len(pic) > 2048:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Profil fotoğrafı URL'si çok uzun",
                )
            current_user.picture = pic
        elif pic.startswith("data:image/"):
            if len(pic) > _MAX_DATA_IMAGE_LEN or not _DATA_IMAGE_RE.match(pic):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Profil fotoğrafı geçersiz veya çok büyük (sıkıştırılmış max ~250KB)",
                )
            current_user.picture = pic
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Geçersiz profil fotoğrafı formatı",
            )

    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/stats", response_model=UserStats)
async def get_my_stats(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcının detaylı istatistiklerini döndürür."""
    return _compute_user_stats(user_id, db)


@router.get("/search/{username}", response_model=List[UserPublicResponse])
async def search_users(
    username: str,
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Kullanıcı adına göre arama yapar (e-posta adresi gizli tutulur)."""
    return (
        db.query(User)
        .filter(User.username.ilike(f"%{username}%"))
        .limit(limit)
        .all()
    )


# ==================== PARAMETERIZED ROUTES (/{user_id}) ====================


@router.get("/{user_id}", response_model=UserPublicResponse)
async def get_user_profile(user_id: int, db: Session = Depends(get_db)):
    """Belirtilen kullanıcının herkese açık profil bilgilerini döndürür (e-posta gizli)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )
    return user


@router.get("/{user_id}/stats", response_model=UserStats)
async def get_user_stats(user_id: int, db: Session = Depends(get_db)):
    """Belirtilen kullanıcının detaylı istatistiklerini döndürür."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )
    return _compute_user_stats(user_id, db)


@router.get("/{user_id}/films", response_model=List[FilmResponse])
async def get_user_films(
    user_id: int,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    viewer_id: Optional[int] = Depends(get_optional_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Belirtilen kullanıcının medya listesini gizlilik kurallarına göre döndürür:
    - Kendi profili: tüm kayıtlar (izleme listesi dahil)
    - Arkadaş: izlenenler ve favoriler (özel izleme listesi gizlenir)
    - Genel ziyaretçi: yalnızca izlenenler
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    query = db.query(Film).filter(Film.user_id == user_id)

    is_owner = viewer_id == user_id
    is_friend = _is_accepted_friend(viewer_id, user_id, db)

    if is_owner:
        films = (
            query.order_by(Film.izlenme_tarihi.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return films

    if is_friend:
        films = (
            query.filter((Film.izlendi == True) | (Film.is_favorite == True))
            .order_by(Film.izlenme_tarihi.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            FilmResponse.model_validate(f).model_copy(update={"is_watchlist": False})
            for f in films
        ]

    films = (
        query.filter(Film.izlendi == True)
        .order_by(Film.izlenme_tarihi.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        FilmResponse.model_validate(f).model_copy(
            update={"is_watchlist": False, "is_favorite": False}
        )
        for f in films
    ]


@router.get("/{user_id}/reviews")
async def get_user_reviews(
    user_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    viewer_id: Optional[int] = Depends(get_optional_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Belirtilen kullanıcının incelemeli içeriklerini döndürür.
    Gizlilik: Kendi profili veya kabul edilmiş arkadaşlar görebilir.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    is_owner = viewer_id == user_id
    is_friend = _is_accepted_friend(viewer_id, user_id, db)
    if not is_owner and not is_friend:
        return []

    films_with_reviews = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.kisisel_yorum.isnot(None),
            Film.kisisel_yorum != "",
        )
        .order_by(Film.izlenme_tarihi.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    from schemas import _serialize_utc

    return [
        {
            "id": film.id,
            "tmdb_id": film.tmdb_id,
            "media_type": film.media_type or "movie",
            "title": film.title,
            "poster_path": film.poster_path,
            "release_date": film.release_date,
            "kisisel_puan": film.kisisel_puan,
            "kisisel_yorum": film.kisisel_yorum,
            "izlenme_tarihi": _serialize_utc(film.izlenme_tarihi),
        }
        for film in films_with_reviews
    ]

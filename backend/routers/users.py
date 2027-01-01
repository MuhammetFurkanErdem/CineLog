from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from dependencies.auth import get_current_user, get_current_user_id
from models import Film, Friendship, User
from schemas import FilmResponse, UserResponse, UserStats, UserUpdate

router = APIRouter()


def _compute_user_stats(user_id: int, db: Session) -> dict:
    """Belirtilen kullanıcı için profil istatistiklerini hesaplar."""
    total_movies = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.izlendi == True)
        .count()
    )

    films_with_rating = (
        db.query(Film)
        .filter(Film.user_id == user_id, Film.kisisel_puan.isnot(None))
        .all()
    )

    if films_with_rating:
        average_rating = round(
            sum(f.kisisel_puan for f in films_with_rating) / len(films_with_rating),
            2,
        )
    else:
        average_rating = 0.0

    total_reviews = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.kisisel_yorum.isnot(None),
            Film.kisisel_yorum != "",
        )
        .count()
    )

    total_followers = (
        db.query(Friendship)
        .filter(Friendship.friend_id == user_id, Friendship.status == "accepted")
        .count()
    )

    total_following = (
        db.query(Friendship)
        .filter(Friendship.user_id == user_id, Friendship.status == "accepted")
        .count()
    )

    now = datetime.utcnow()
    start_of_month = datetime(now.year, now.month, 1)
    movies_this_month = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.izlenme_tarihi >= start_of_month,
            Film.izlendi == True,
        )
        .count()
    )

    start_of_year = datetime(now.year, 1, 1)
    movies_this_year = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.izlenme_tarihi >= start_of_year,
            Film.izlendi == True,
        )
        .count()
    )

    badges = []
    if total_movies >= 100:
        badges.append({"name": "🎬 Sinema Gurmesi", "rarity": "legendary"})
    elif total_movies >= 50:
        badges.append({"name": "🎬 Film Tutkunları", "rarity": "rare"})
    elif total_movies >= 10:
        badges.append({"name": "🎬 İlk Adım", "rarity": "common"})

    if total_reviews >= 50:
        badges.append({"name": "✍️ Eleştirmen", "rarity": "legendary"})
    elif total_reviews >= 20:
        badges.append({"name": "✍️ Yorum Yazarı", "rarity": "rare"})

    if average_rating and average_rating >= 8.5:
        badges.append({"name": "⭐ İyi Gözlü", "rarity": "rare"})

    total_watch_time = total_movies * 120  # Ortalama film süresi 120 dk
    total_watch_hours = total_watch_time // 60

    return {
        "total_movies": total_movies,
        "total_series": 0,
        "average_rating": average_rating,
        "total_watch_time": total_watch_time,
        "total_reviews": total_reviews,
        "total_followers": total_followers,
        "total_following": total_following,
        "movies_this_month": movies_this_month,
        "movies_this_year": movies_this_year,
        "series_watching": 0,
        "series_completed": 0,
        "total_watch_hours": total_watch_hours,
        "badges": badges,
    }


# ==================== STATIC / PREFIX ROUTES (BEFORE /{user_id}) ====================


@router.get("/me", response_model=UserResponse)
async def get_my_profile(current_user: User = Depends(get_current_user)):
    """
    Kullanıcının kendi profil bilgilerini döndürür.
    """
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_my_profile(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının kendi profil bilgilerini günceller.
    """
    if user_data.username is not None:
        username = user_data.username.lower().strip()
        if not username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kullanıcı adı boş olamaz",
            )

        if len(username) < 3 or len(username) > 20:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kullanıcı adı 3-20 karakter arası olmalıdır",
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

    db.commit()
    db.refresh(current_user)

    return current_user


@router.get("/me/stats", response_model=UserStats)
async def get_my_stats(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının detaylı istatistiklerini döndürür.
    """
    return _compute_user_stats(user_id, db)


@router.get("/search/{username}", response_model=List[UserResponse])
async def search_users(username: str, db: Session = Depends(get_db)):
    """
    Kullanıcı adına göre arama yapar.
    """
    return (
        db.query(User)
        .filter(User.username.ilike(f"%{username}%"))
        .limit(20)
        .all()
    )


# ==================== PARAMETERIZED ROUTES (/{user_id}) ====================


@router.get("/{user_id}", response_model=UserResponse)
async def get_user_profile(user_id: int, db: Session = Depends(get_db)):
    """
    Belirtilen kullanıcının profil bilgilerini döndürür.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    return user


@router.get("/{user_id}/stats", response_model=UserStats)
async def get_user_stats(user_id: int, db: Session = Depends(get_db)):
    """
    Belirtilen kullanıcının detaylı istatistiklerini döndürür.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    return _compute_user_stats(user_id, db)


@router.get("/{user_id}/films", response_model=List[FilmResponse])
async def get_user_films(user_id: int, db: Session = Depends(get_db)):
    """
    Belirtilen kullanıcının film listesini döndürür.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    return db.query(Film).filter(Film.user_id == user_id).all()


@router.get("/{user_id}/reviews")
async def get_user_reviews(user_id: int, db: Session = Depends(get_db)):
    """
    Belirtilen kullanıcının incelemeli filmlerini döndürür.
    kisisel_yorum alanı dolu olan filmler.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    films_with_reviews = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.kisisel_yorum.isnot(None),
            Film.kisisel_yorum != "",
        )
        .order_by(Film.izlenme_tarihi.desc())
        .all()
    )

    return [
        {
            "id": film.id,
            "tmdb_id": film.tmdb_id,
            "title": film.title,
            "poster_path": film.poster_path,
            "release_date": film.release_date,
            "kisisel_puan": film.kisisel_puan,
            "kisisel_yorum": film.kisisel_yorum,
            "izlenme_tarihi": film.izlenme_tarihi,
        }
        for film in films_with_reviews
    ]

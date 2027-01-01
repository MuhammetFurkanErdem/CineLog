"""Friendship and compatibility endpoints for the social router."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from database import get_db
from dependencies.auth import get_current_user_id
from models import Film, Friendship, User
from schemas import (
    CompatibilityScore,
    FriendshipCreate,
    FriendshipResponse,
    FriendshipUpdate,
    FriendshipWithUser,
    UserPublicResponse,
)

router = APIRouter()


@router.post("/friends/request", response_model=FriendshipResponse)
async def send_friend_request(
    friend_data: FriendshipCreate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Arkadaşlık isteği gönderir."""
    if user_id == friend_data.friend_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Kendinize arkadaşlık isteği gönderemezsiniz",
        )

    friend = db.query(User).filter(User.id == friend_data.friend_id).first()
    if not friend:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    existing = (
        db.query(Friendship)
        .filter(
            or_(
                and_(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == friend_data.friend_id,
                ),
                and_(
                    Friendship.user_id == friend_data.friend_id,
                    Friendship.friend_id == user_id,
                ),
            ),
            or_(
                Friendship.status == "pending",
                Friendship.status == "accepted",
            ),
        )
        .first()
    )

    if existing:
        if existing.status == "pending":
            detail = "Bu kullanıcıya zaten bir arkadaşlık isteği gönderdiniz veya bu kullanıcıdan bir istek bekliyor"
        else:
            detail = "Bu kullanıcıyla zaten arkadaşsınız"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )

    friendship = Friendship(
        user_id=user_id,
        friend_id=friend_data.friend_id,
        status="pending",
    )

    db.add(friendship)
    db.commit()
    db.refresh(friendship)

    return friendship


@router.get("/friends/requests", response_model=List[FriendshipWithUser])
async def get_friend_requests(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcıya gelen arkadaşlık isteklerini döndürür (e-posta gizli, N+1 yok)."""
    requests = (
        db.query(Friendship)
        .options(joinedload(Friendship.user))
        .filter(
            Friendship.friend_id == user_id,
            Friendship.status == "pending",
        )
        .all()
    )

    return [
        {
            "id": req.id,
            "user_id": req.user_id,
            "friend_id": req.friend_id,
            "status": req.status,
            "created_at": req.created_at,
            "user": req.user,
        }
        for req in requests
        if req.user
    ]


@router.put("/friends/requests/{friendship_id}")
async def respond_to_friend_request(
    friendship_id: int,
    response: FriendshipUpdate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Arkadaşlık isteğini kabul eder (çift yönlü) veya reddeder."""
    friendship = (
        db.query(Friendship)
        .filter(
            Friendship.id == friendship_id,
            Friendship.friend_id == user_id,
        )
        .first()
    )

    if not friendship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arkadaşlık isteği bulunamadı",
        )

    if response.status == "rejected":
        db.delete(friendship)
        db.commit()
        return {"message": "Arkadaşlık isteği reddedildi"}

    friendship.status = "accepted"

    reverse_friendship = (
        db.query(Friendship)
        .filter(
            Friendship.user_id == user_id,
            Friendship.friend_id == friendship.user_id,
        )
        .first()
    )

    if not reverse_friendship:
        reverse_friendship = Friendship(
            user_id=user_id,
            friend_id=friendship.user_id,
            status="accepted",
        )
        db.add(reverse_friendship)
    else:
        reverse_friendship.status = "accepted"

    db.commit()
    db.refresh(friendship)

    return friendship


@router.get("/friends", response_model=List[UserPublicResponse])
async def get_following(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Kullanıcının kabul edilmiş arkadaş bağlantılarını döndürür (e-posta gizli)."""
    following_ids = [
        row[0]
        for row in db.query(Friendship.friend_id)
        .filter(
            Friendship.user_id == user_id,
            Friendship.status == "accepted",
        )
        .all()
    ]

    follower_ids = [
        row[0]
        for row in db.query(Friendship.user_id)
        .filter(
            Friendship.friend_id == user_id,
            Friendship.status == "accepted",
        )
        .all()
    ]

    friend_ids = list(set(following_ids + follower_ids))
    if not friend_ids:
        return []

    return db.query(User).filter(User.id.in_(friend_ids)).all()


@router.get("/friends/status/{target_user_id}")
async def get_friendship_status(
    target_user_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Belirli bir kullanıcıyla arkadaşlık durumunu kontrol eder."""
    my_request = (
        db.query(Friendship)
        .filter(
            Friendship.user_id == user_id,
            Friendship.friend_id == target_user_id,
        )
        .first()
    )

    their_request = (
        db.query(Friendship)
        .filter(
            Friendship.user_id == target_user_id,
            Friendship.friend_id == user_id,
        )
        .first()
    )

    is_following = bool(my_request and my_request.status == "accepted")
    is_follower = bool(their_request and their_request.status == "accepted")
    is_friend = is_following and is_follower
    has_pending_sent = bool(my_request and my_request.status == "pending")
    has_pending_received = bool(their_request and their_request.status == "pending")

    return {
        "isFollowing": is_following,
        "isFollower": is_follower,
        "isFriend": is_friend,
        "hasPendingSent": has_pending_sent,
        "hasPendingReceived": has_pending_received,
        "pendingRequestId": their_request.id if has_pending_received else None,
    }


@router.delete("/friends/{friend_id}")
async def unfollow_user(
    friend_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Arkadaşlıktan çıkar (her iki yönden de ilişki kaldırılır)."""
    friendships = (
        db.query(Friendship)
        .filter(
            or_(
                and_(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == friend_id,
                ),
                and_(
                    Friendship.user_id == friend_id,
                    Friendship.friend_id == user_id,
                ),
            ),
            Friendship.status == "accepted",
        )
        .all()
    )

    if not friendships:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bu kullanıcıyla arkadaş değilsiniz",
        )

    for friendship in friendships:
        db.delete(friendship)

    db.commit()

    return {"message": "Arkadaşlıktan çıkıldı"}


@router.get("/compatibility/{friend_id}", response_model=CompatibilityScore)
async def get_compatibility_score(
    friend_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """İki kullanıcı arasındaki uyum skorunu izlenen/favori içerikler üzerinden hesaplar."""
    friend = db.query(User).filter(User.id == friend_id).first()
    if not friend:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    user_films = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            or_(Film.izlendi == True, Film.is_favorite == True, Film.kisisel_puan.isnot(None)),
        )
        .all()
    )
    friend_films = (
        db.query(Film)
        .filter(
            Film.user_id == friend_id,
            or_(Film.izlendi == True, Film.is_favorite == True, Film.kisisel_puan.isnot(None)),
        )
        .all()
    )

    user_keys = {(film.media_type or "movie", film.tmdb_id) for film in user_films}
    friend_keys = {(film.media_type or "movie", film.tmdb_id) for film in friend_films}

    common_films = user_keys.intersection(friend_keys)
    total_unique = len(user_keys.union(friend_keys))

    if total_unique == 0:
        compatibility_percentage = 0.0
    else:
        compatibility_percentage = round((len(common_films) / total_unique) * 100, 2)

    return {
        "user1_id": user_id,
        "user2_id": friend_id,
        "common_films": len(common_films),
        "user1_total_films": len(user_films),
        "user2_total_films": len(friend_films),
        "compatibility_percentage": compatibility_percentage,
    }

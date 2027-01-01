"""Social feed, activity likes, and activity comments endpoints."""
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from database import get_db
from dependencies.auth import get_current_user, get_current_user_id
from models import ActivityComment, ActivityLike, Film, Friendship, User
from schemas import (
    ActivityCommentCreate,
    ActivityCommentResponse,
    ActivityCommentUpdate,
    ActivityLikesAndComments,
    FeedItem,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/feed", response_model=List[FeedItem])
async def get_social_feed(
    limit: int = 20,
    source: str = "all",  # all, friends, me
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Son eklenen filmleri döndürür (sosyal akış).
    source: 'all' = arkadaşlar + ben, 'friends' = sadece arkadaşlar, 'me' = sadece ben
    """
    logger.debug("Feed request: user_id=%d source=%s limit=%d", user_id, source, limit)

    base_query = db.query(Film).options(joinedload(Film.user))

    if source == "me":
        films = (
            base_query.filter(Film.user_id == user_id)
            .order_by(Film.izlenme_tarihi.desc())
            .limit(limit)
            .all()
        )
    elif source == "friends":
        friendships = (
            db.query(Friendship)
            .filter(
                or_(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == user_id,
                ),
                Friendship.status == "accepted",
            )
            .all()
        )

        friend_ids = list(
            {
                friendship.friend_id
                if friendship.user_id == user_id
                else friendship.user_id
                for friendship in friendships
            }
        )

        logger.debug("Resolved %d friend IDs for user_id=%d", len(friend_ids), user_id)

        if not friend_ids:
            return []

        films = (
            base_query.filter(Film.user_id.in_(friend_ids))
            .order_by(Film.izlenme_tarihi.desc())
            .limit(limit)
            .all()
        )
    else:
        friendships = (
            db.query(Friendship)
            .filter(
                or_(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == user_id,
                ),
                Friendship.status == "accepted",
            )
            .all()
        )

        friend_ids = list(
            {user_id}
            | {
                friendship.friend_id
                if friendship.user_id == user_id
                else friendship.user_id
                for friendship in friendships
            }
        )

        films = (
            base_query.filter(Film.user_id.in_(friend_ids))
            .order_by(Film.izlenme_tarihi.desc())
            .limit(limit)
            .all()
        )

    return [{"user": film.user, "film": film} for film in films if film.user]


# ==================== LIKE ENDPOINTS ====================


@router.post("/activity/{film_id}/like")
async def like_activity(
    film_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Bir aktiviteyi beğenir."""
    film = db.query(Film).filter(Film.id == film_id).first()
    if not film:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aktivite bulunamadı",
        )

    existing_like = (
        db.query(ActivityLike)
        .filter(
            ActivityLike.user_id == user_id,
            ActivityLike.film_id == film_id,
        )
        .first()
    )

    if existing_like:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu aktiviteyi zaten beğendiniz",
        )

    new_like = ActivityLike(user_id=user_id, film_id=film_id)
    db.add(new_like)
    db.commit()
    db.refresh(new_like)

    return {"message": "Aktivite beğenildi", "like_id": new_like.id}


@router.delete("/activity/{film_id}/like")
async def unlike_activity(
    film_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Aktivite beğenisini kaldırır."""
    like = (
        db.query(ActivityLike)
        .filter(
            ActivityLike.user_id == user_id,
            ActivityLike.film_id == film_id,
        )
        .first()
    )

    if not like:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Beğeni bulunamadı",
        )

    db.delete(like)
    db.commit()

    return {"message": "Beğeni kaldırıldı"}


@router.get("/activity/{film_id}/interactions", response_model=ActivityLikesAndComments)
async def get_activity_interactions(
    film_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Bir aktivitenin beğeni ve yorumlarını getirir (N+1 olmadan eager-load)."""
    likes = (
        db.query(ActivityLike)
        .options(joinedload(ActivityLike.user))
        .filter(ActivityLike.film_id == film_id)
        .all()
    )

    comments = (
        db.query(ActivityComment)
        .options(joinedload(ActivityComment.user))
        .filter(ActivityComment.film_id == film_id)
        .order_by(ActivityComment.created_at.desc())
        .all()
    )

    is_liked_by_me = any(like.user_id == user_id for like in likes)

    likes_with_user = [
        {
            "id": like.id,
            "user_id": like.user_id,
            "film_id": like.film_id,
            "created_at": like.created_at,
            "user": like.user,
        }
        for like in likes
        if like.user
    ]

    comments_with_user = [
        {
            "id": comment.id,
            "user_id": comment.user_id,
            "film_id": comment.film_id,
            "content": comment.content,
            "created_at": comment.created_at,
            "user": comment.user,
        }
        for comment in comments
        if comment.user
    ]

    return {
        "like_count": len(likes),
        "comment_count": len(comments),
        "is_liked_by_me": is_liked_by_me,
        "likes": likes_with_user,
        "comments": comments_with_user,
    }


# ==================== COMMENT ENDPOINTS ====================


@router.post("/activity/{film_id}/comment", response_model=ActivityCommentResponse)
async def add_comment(
    film_id: int,
    comment_data: ActivityCommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Bir aktiviteye yorum ekler."""
    content = comment_data.content.strip()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yorum içeriği boş olamaz",
        )

    film = db.query(Film).filter(Film.id == film_id).first()
    if not film:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aktivite bulunamadı",
        )

    new_comment = ActivityComment(
        user_id=current_user.id,
        film_id=film_id,
        content=content,
    )
    db.add(new_comment)
    db.commit()
    db.refresh(new_comment)

    return {
        "id": new_comment.id,
        "user_id": new_comment.user_id,
        "film_id": new_comment.film_id,
        "content": new_comment.content,
        "created_at": new_comment.created_at,
        "user": current_user,
    }


@router.put("/activity/comment/{comment_id}", response_model=ActivityCommentResponse)
async def update_comment(
    comment_id: int,
    comment_data: ActivityCommentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Yorumu günceller (sadece yorum sahibi)."""
    content = comment_data.content.strip()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yorum içeriği boş olamaz",
        )

    comment = (
        db.query(ActivityComment).filter(ActivityComment.id == comment_id).first()
    )

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Yorum bulunamadı",
        )

    if comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu yorumu düzenleme yetkiniz yok",
        )

    comment.content = content
    db.commit()
    db.refresh(comment)

    return {
        "id": comment.id,
        "user_id": comment.user_id,
        "film_id": comment.film_id,
        "content": comment.content,
        "created_at": comment.created_at,
        "user": current_user,
    }


@router.delete("/activity/comment/{comment_id}")
async def delete_comment(
    comment_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Yorumu siler (sadece yorum sahibi)."""
    logger.debug("Delete comment request: user_id=%d comment_id=%d", user_id, comment_id)

    comment = (
        db.query(ActivityComment).filter(ActivityComment.id == comment_id).first()
    )

    if not comment:
        logger.debug("Comment not found: comment_id=%d", comment_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Yorum bulunamadı",
        )

    if comment.user_id != user_id:
        logger.warning(
            "Delete comment forbidden: owner=%d requester=%d comment_id=%d",
            comment.user_id,
            user_id,
            comment_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu yorumu silme yetkiniz yok",
        )

    db.delete(comment)
    db.commit()

    logger.info("Comment deleted: comment_id=%d user_id=%d", comment_id, user_id)
    return {"message": "Yorum silindi"}

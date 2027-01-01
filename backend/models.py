from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


def _utc_now() -> datetime:
    """Timezone-naive UTC datetime (mevcut PostgreSQL TIMESTAMP sütunlarıyla uyumlu)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    """Kullanıcı tablosu - Email/Şifre veya Google OAuth ile giriş yapan kullanıcılar"""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    display_name = Column(String(80), nullable=True)
    bio = Column(Text, nullable=True)
    password_hash = Column(String, nullable=True)
    picture = Column(Text, nullable=True)
    google_id = Column(String, unique=True, index=True, nullable=True)
    created_at = Column(DateTime, default=_utc_now)

    # İlişkiler
    films = relationship("Film", back_populates="user", cascade="all, delete-orphan")
    friendships_sent = relationship(
        "Friendship",
        foreign_keys="Friendship.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    friendships_received = relationship(
        "Friendship",
        foreign_keys="Friendship.friend_id",
        back_populates="friend",
        cascade="all, delete-orphan",
    )


class Film(Base):
    """Medya kütüphanesi tablosu - Kullanıcının film, dizi ve anime kayıtları"""

    __tablename__ = "films"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    media_type = Column(String(20), default="movie", server_default="movie", nullable=False, index=True)
    tmdb_id = Column(Integer, nullable=False, index=True)  # TMDB / TVMaze / MAL ID
    title = Column(String, nullable=False)
    poster_path = Column(String, nullable=True)
    release_date = Column(String, nullable=True)
    overview = Column(Text, nullable=True)
    genres = Column(Text, nullable=True)  # JSON list of genre strings
    runtime_minutes = Column(Integer, nullable=True)

    # Kullanıcıya özel alanlar
    kisisel_puan = Column(Float, nullable=True)
    kisisel_yorum = Column(Text, nullable=True)
    izlendi = Column(Boolean, default=False)
    is_favorite = Column(Boolean, default=False)
    is_watchlist = Column(Boolean, default=False)
    izlenme_tarihi = Column(DateTime, default=_utc_now, index=True)

    # İlişkiler
    user = relationship("User", back_populates="films")
    likes = relationship(
        "ActivityLike",
        back_populates="film",
        cascade="all, delete-orphan",
    )
    comments = relationship(
        "ActivityComment",
        back_populates="film",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("user_id", "media_type", "tmdb_id", name="uq_user_media"),
        Index("ix_films_user_watched", "user_id", "izlendi"),
        {"sqlite_autoincrement": True},
    )


class Friendship(Base):
    """Arkadaşlık tablosu - Kullanıcılar arası arkadaşlık ilişkileri"""

    __tablename__ = "friendships"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    friend_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String, default="pending", index=True)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)

    # İlişkiler
    user = relationship("User", foreign_keys=[user_id], back_populates="friendships_sent")
    friend = relationship("User", foreign_keys=[friend_id], back_populates="friendships_received")

    __table_args__ = (
        UniqueConstraint("user_id", "friend_id", name="uq_friendship_pair"),
        {"sqlite_autoincrement": True},
    )


class ActivityLike(Base):
    """Aktivite beğeni tablosu"""

    __tablename__ = "activity_likes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    film_id = Column(Integer, ForeignKey("films.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=_utc_now)

    # İlişkiler
    user = relationship("User")
    film = relationship("Film", back_populates="likes")

    __table_args__ = (
        UniqueConstraint("user_id", "film_id", name="uq_user_film_like"),
        {"sqlite_autoincrement": True},
    )


class ActivityComment(Base):
    """Aktivite yorum tablosu"""

    __tablename__ = "activity_comments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    film_id = Column(Integer, ForeignKey("films.id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utc_now)

    # İlişkiler
    user = relationship("User")
    film = relationship("Film", back_populates="comments")

    __table_args__ = ({"sqlite_autoincrement": True},)

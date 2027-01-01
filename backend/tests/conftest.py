"""
Shared pytest fixtures and helpers for fully offline backend tests.
Uses in-memory SQLite with foreign key enforcement enabled and zero external network calls.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Callable, Optional

# Configure test environment BEFORE importing application modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "pytest-offline-secret-key-do-not-use-in-prod"
os.environ["TMDB_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = "test-google-client-id"

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from config import get_settings

get_settings.cache_clear()

from database import Base, get_db  # noqa: E402
from main import app  # noqa: E402
from models import Film, User  # noqa: E402
from utils.security import create_access_token, hash_password  # noqa: E402


TEST_ENGINE = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(TEST_ENGINE, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    """SQLite üzerinde PostgreSQL gibi yabancı anahtar (FK) kısıtlarını zorunlu kılar."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


@pytest.fixture()
def db_session() -> Session:
    """Her test için temiz in-memory SQLite veritabanı session'ı sağlar."""
    Base.metadata.create_all(bind=TEST_ENGINE)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=TEST_ENGINE)


@pytest.fixture()
def client(db_session: Session):
    """FastAPI TestClient (get_db in-memory test DB ile override edilir)."""

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def create_user(db_session: Session) -> Callable[..., User]:
    """Test veritabanında kullanıcı oluşturma yardımcısı."""

    def _create_user(
        username: str = "testuser",
        email: str = "testuser@example.com",
        password: Optional[str] = "StrongPass1",
        google_id: Optional[str] = None,
        picture: Optional[str] = None,
    ) -> User:
        user = User(
            username=username.lower().strip(),
            email=email.strip().lower(),
            password_hash=hash_password(password) if password is not None else None,
            google_id=google_id,
            picture=picture,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _create_user


@pytest.fixture()
def make_token() -> Callable[..., str]:
    """Belirtilen kullanıcı ID'si için JWT access token üretir."""

    def _make_token(
        user_id,
        email: str = "testuser@example.com",
        expires_delta: Optional[timedelta] = None,
        extra: Optional[dict] = None,
    ) -> str:
        payload = {"sub": str(user_id), "email": email}
        if extra:
            payload.update(extra)
        return create_access_token(payload, expires_delta=expires_delta)

    return _make_token


@pytest.fixture()
def auth_headers(make_token) -> Callable[..., dict[str, str]]:
    """Kullanıcı veya token için Authorization Bearer başlığı üretir."""

    def _auth_headers(user_or_token, scheme: str = "Bearer") -> dict[str, str]:
        if isinstance(user_or_token, User):
            token = make_token(user_or_token.id, email=user_or_token.email)
        else:
            token = str(user_or_token)
        return {"Authorization": f"{scheme} {token}"}

    return _auth_headers


@pytest.fixture()
def create_film(db_session: Session) -> Callable[..., Film]:
    """Test veritabanında kullanıcıya ait film kaydı oluşturur."""

    def _create_film(
        user: User,
        tmdb_id: int = 550,
        title: str = "Fight Club",
        poster_path: Optional[str] = "/fightclub.jpg",
        release_date: Optional[str] = "1999-10-15",
        overview: Optional[str] = "An insomniac office worker...",
        kisisel_puan: Optional[float] = 9.0,
        kisisel_yorum: Optional[str] = "Harika film",
        izlendi: bool = True,
        is_favorite: bool = False,
        is_watchlist: bool = False,
    ) -> Film:
        film = Film(
            user_id=user.id,
            tmdb_id=tmdb_id,
            title=title,
            poster_path=poster_path,
            release_date=release_date,
            overview=overview,
            kisisel_puan=kisisel_puan,
            kisisel_yorum=kisisel_yorum,
            izlendi=izlendi,
            is_favorite=is_favorite,
            is_watchlist=is_watchlist,
        )
        db_session.add(film)
        db_session.commit()
        db_session.refresh(film)
        return film

    return _create_film

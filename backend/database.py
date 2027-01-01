import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

from config import get_settings

settings = get_settings()

# Production'da Neon PostgreSQL URL düzeltmesini kullan
database_url = settings.processed_database_url
is_sqlite = database_url.startswith("sqlite")
is_serverless = bool(os.getenv("VERCEL"))

engine_kwargs: dict = {}
if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
elif is_serverless:
    # Vercel Serverless + Neon PgBouncer (-pooler) üzerinde NullPool kullanılır:
    # boşta kalan bağlantılar Neon'u gereksiz uyanık tutmaz ve scale-to-zero sonrası bayat bağlantı oluşmaz.
    engine_kwargs["poolclass"] = NullPool
else:
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(database_url, **engine_kwargs)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


def get_db():
    """
    Veritabanı session'ı için dependency.
    Her istek için yeni bir session oluşturur ve isteğin sonunda kapatır.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """
    Veritabanı tablolarını oluşturur (idempotent).
    Uygulama başlangıcında çağrılır.
    """
    from models import ActivityComment, ActivityLike, Film, Friendship, User  # noqa: F401

    Base.metadata.create_all(bind=engine)

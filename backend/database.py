import logging
import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

from config import get_settings

logger = logging.getLogger(__name__)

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

_db_initialized = False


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


def _apply_schema_migrations(target_engine) -> None:
    """
    Mevcut veritabanlarını (Neon PostgreSQL veya yerel SQLite) yeni sütun ve indekslerle
    veri kaybı olmadan, idempotent biçimde günceller.
    """
    dialect = target_engine.dialect.name
    with target_engine.begin() as conn:
        if dialect == "postgresql":
            statements = [
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name VARCHAR(80)",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS bio TEXT",
                "ALTER TABLE users ALTER COLUMN picture TYPE TEXT",
                "ALTER TABLE films ADD COLUMN IF NOT EXISTS media_type VARCHAR(20) NOT NULL DEFAULT 'movie'",
                "ALTER TABLE films ADD COLUMN IF NOT EXISTS genres TEXT",
                "ALTER TABLE films ADD COLUMN IF NOT EXISTS runtime_minutes INTEGER",
                "ALTER TABLE films DROP CONSTRAINT IF EXISTS uq_user_film",
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_media_idx ON films (user_id, media_type, tmdb_id)",
                "CREATE INDEX IF NOT EXISTS ix_films_media_type ON films (media_type)",
                "CREATE INDEX IF NOT EXISTS ix_films_izlenme_tarihi ON films (izlenme_tarihi)",
                "CREATE INDEX IF NOT EXISTS ix_films_user_watched ON films (user_id, izlendi)",
                "CREATE INDEX IF NOT EXISTS ix_friendships_user_id ON friendships (user_id)",
                "CREATE INDEX IF NOT EXISTS ix_friendships_friend_id ON friendships (friend_id)",
                "CREATE INDEX IF NOT EXISTS ix_friendships_status ON friendships (status)",
                "CREATE INDEX IF NOT EXISTS ix_activity_likes_film_id ON activity_likes (film_id)",
                "CREATE INDEX IF NOT EXISTS ix_activity_comments_film_id ON activity_comments (film_id)",
            ]
            for stmt in statements:
                try:
                    conn.execute(text(stmt))
                except Exception as exc:
                    logger.warning("Postgres schema migration step skipped (%s): %s", stmt, exc)
        elif dialect == "sqlite":
            user_cols = {
                row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
            }
            if "display_name" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN display_name VARCHAR(80)"))
            if "bio" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN bio TEXT"))

            film_cols = {
                row[1] for row in conn.execute(text("PRAGMA table_info(films)")).fetchall()
            }
            if "media_type" not in film_cols:
                conn.execute(
                    text("ALTER TABLE films ADD COLUMN media_type VARCHAR(20) NOT NULL DEFAULT 'movie'")
                )
            if "genres" not in film_cols:
                conn.execute(text("ALTER TABLE films ADD COLUMN genres TEXT"))
            if "runtime_minutes" not in film_cols:
                conn.execute(text("ALTER TABLE films ADD COLUMN runtime_minutes INTEGER"))

            for idx_stmt in [
                "CREATE INDEX IF NOT EXISTS ix_films_media_type ON films (media_type)",
                "CREATE INDEX IF NOT EXISTS ix_films_izlenme_tarihi ON films (izlenme_tarihi)",
                "CREATE INDEX IF NOT EXISTS ix_films_user_watched ON films (user_id, izlendi)",
                "CREATE INDEX IF NOT EXISTS ix_friendships_user_id ON friendships (user_id)",
                "CREATE INDEX IF NOT EXISTS ix_friendships_friend_id ON friendships (friend_id)",
                "CREATE INDEX IF NOT EXISTS ix_friendships_status ON friendships (status)",
                "CREATE INDEX IF NOT EXISTS ix_activity_likes_film_id ON activity_likes (film_id)",
                "CREATE INDEX IF NOT EXISTS ix_activity_comments_film_id ON activity_comments (film_id)",
            ]:
                conn.execute(text(idx_stmt))


def init_db(force: bool = False):
    """
    Veritabanı tablolarını oluşturur ve idempotent şema güncellemelerini uygular.
    Sıcak instance içinde gereksiz tekrar çağrıları önler.
    """
    global _db_initialized
    if _db_initialized and not force:
        return

    from models import ActivityComment, ActivityLike, Film, Friendship, User  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _apply_schema_migrations(engine)
    _db_initialized = True

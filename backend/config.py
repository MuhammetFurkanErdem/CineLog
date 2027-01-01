from functools import lru_cache
import json
import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "your-secret-key-change-this-in-production"

DEFAULT_CORS_ORIGINS: list[str] = [
    "http://localhost:5173",
    "http://localhost:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://127.0.0.1:5175",
    # Vercel (production & preview deployments)
    "https://cinelog.vercel.app",
    "https://cine-log.vercel.app",
    "https://cinelog-beryl.vercel.app",
    "https://cinelog-furkan-erdems-projects.vercel.app",
    "https://cinelog-git-main-furkan-erdems-projects.vercel.app",
    "https://cinelog-git-main-muhammetfurkanerdems-projects.vercel.app",
    "https://cinelog-muhammetfurkanerdems-projects.vercel.app",
]


class Settings(BaseSettings):
    """Uygulama ayarları - ortam değişkenleri ve .env dosyasından yüklenir."""

    # Database - Production'da Neon PostgreSQL, development'ta SQLite
    database_url: str = "sqlite:///./cinelog.db"

    @property
    def processed_database_url(self) -> str:
        """PostgreSQL/Neon URL düzeltmesi (postgres:// -> postgresql:// ve POSTGRES_URL fallback)."""
        raw_url = self.database_url
        if raw_url == "sqlite:///./cinelog.db":
            raw_url = os.getenv("POSTGRES_URL") or raw_url
        if raw_url.startswith("postgres://"):
            return raw_url.replace("postgres://", "postgresql://", 1)
        return raw_url

    # JWT ayarları (varsayılan 7 gün - hobi uygulaması için kesintisiz oturum)
    secret_key: str = DEFAULT_SECRET_KEY
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 10080

    # Google OAuth ayarları
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:5174/callback"

    # TMDB API ayarları
    tmdb_api_key: str = ""
    tmdb_base_url: str = "https://api.themoviedb.org/3"

    # İsteğe bağlı virgülle ayrılmış ek CORS origin listesi (CORS_ORIGINS env)
    cors_origins_env: str = Field(default="", validation_alias="CORS_ORIGINS")

    @property
    def cors_origins(self) -> list[str]:
        """Varsayılan CORS origin listesini isteğe bağlı CORS_ORIGINS env değişkeniyle birleştirir."""
        origins = list(DEFAULT_CORS_ORIGINS)
        raw = (self.cors_origins_env or "").strip()
        if raw:
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    extras = [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    extras = [item.strip() for item in raw.split(",") if item.strip()]
            else:
                extras = [item.strip() for item in raw.split(",") if item.strip()]

            for origin in extras:
                if origin not in origins:
                    origins.append(origin)
        return origins

    # SMTP ve Mail Ayarları
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    frontend_url: str = "https://cinelog-beryl.vercel.app"

    # Environment
    environment: str = "development"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    """Ayarları singleton olarak döndürür."""
    return Settings()

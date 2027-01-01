from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from config import DEFAULT_SECRET_KEY, get_settings
from database import init_db
from routers import ai, auth, external, movies, social, users

logger = logging.getLogger(__name__)

# Ayarları yükle
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Uygulama yaşam döngüsü: güvenlik kontrolü ve veritabanı tablolarının hazırlanması.
    AI öneri modeli soğuk başlangıcı geciktirmemek için ilk /api/ai/* isteğinde lazy-load edilir.
    """
    current_settings = get_settings()
    if current_settings.is_production and (
        not current_settings.secret_key
        or current_settings.secret_key == DEFAULT_SECRET_KEY
    ):
        logger.warning(
            "Production ortamında varsayılan SECRET_KEY kullanılıyor! "
            "Lütfen güçlü ve benzersiz bir SECRET_KEY ortam değişkeni tanımlayın."
        )

    init_db()
    logger.info("Veritabanı başlatıldı")

    yield


# FastAPI uygulamasını oluştur
app = FastAPI(
    title="CineLog API",
    description="Film takip ve sosyal paylaşım uygulaması",
    version="1.0.0",
    lifespan=lifespan,
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        # Google OAuth popup penceresinin postMessage ile ana pencereye dönebilmesi için
        # unsafe-none yerine daha güvenli same-origin-allow-popups kullanılır.
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        # Tarayıcı MIME-sniffing saldırılarını engeller.
        response.headers["X-Content-Type-Options"] = "nosniff"
        # Çapraz kaynak isteklerde tam URL yerine yalnızca origin bilgisini gönderir.
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response


# Middleware'leri ekle
app.add_middleware(SecurityHeadersMiddleware)

# CORS ayarları (useProfile.ts tarafından gönderilen Cache-Control başlığı izinli tutulur)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https://cinelog-[a-z0-9-]+-furkan-erdems-projects\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Cache-Control",
        "Origin",
        "X-Requested-With",
    ],
)

# Router'ları ekle
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(movies.router, prefix="/api/movies", tags=["Movies"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(social.router, prefix="/api/social", tags=["Social"])
app.include_router(ai.router, prefix="/api/ai", tags=["AI Recommendations"])
app.include_router(external.router, prefix="/api/external", tags=["External APIs"])


@app.get("/")
async def root():
    """API ana endpoint"""
    return {
        "message": "CineLog API'ye hoş geldiniz!",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    """Sağlık kontrolü endpoint"""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

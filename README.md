# CineLog

[![CI](https://github.com/MuhammetFurkanErdem/CineLog/actions/workflows/ci.yml/badge.svg)](https://github.com/MuhammetFurkanErdem/CineLog/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-7-646CFF?logo=vite&logoColor=white)](https://vite.dev/)

**CineLog**, sinema, dizi ve anime tutkunları için geliştirilmiş tam kapsamlı (full-stack) bir **medya takip, inceleme, sosyal akış ve kişiselleştirilmiş öneri platformudur**.

Kullanıcılar izledikleri film, dizi ve animeleri tek veritabanında takip edebilir, puanlayabilir, kişisel incelemeler yazabilir, favori ve izleme listeleri oluşturabilir, arkadaşlarıyla sinema uyum skorlarını karşılaştırabilir, sosyal akışta beğeni/yorum etkileşimine girebilir ve izleme geçmişine dayalı anlık TMDB önerileriyle yeni yapımlar keşfedebilir.

**Canlı Demo:** [https://cinelog-beryl.vercel.app](https://cinelog-beryl.vercel.app)

---

## Mimari Genel Bakış

```mermaid
flowchart LR
    FE["React 19 + Vite Frontend<br/>(Vercel)"]
    AUTH["Centralized JWT Auth<br/>HTTPBearer + bcrypt (UTF-8) + Rate Limit"]
    API["FastAPI Routers<br/>(Vercel Fluid Compute)<br/>auth | movies | users | social | ai | external"]
    DB[("Neon PostgreSQL (Prod)<br/>SQLite (Dev / Test)")]
    EXT["External APIs (Cached Proxy)<br/>TMDB | TVMaze | Jikan + AniList Fallback"]

    FE -- "HTTPS / JSON + Bearer JWT" --> AUTH
    AUTH --> API
    API --> DB
    API --> EXT
```

### Öne Çıkan Özellikler
- **Kimlik Doğrulama & Güvenlik:** E-posta/şifre kayıt & giriş (UTF-8 72-byte güvenli `bcrypt`), Google OAuth 2.0 hesap bağlama, tek kullanımlık şifre sıfırlama akışı, 7 günlük JWT + `/refresh` ve IP bazlı hız sınırlama.
- **Çoklu Medya Takibi (Film, Dizi, Anime):** TMDB (film detayları, benzer filmler, TR izleme platformları), TVMaze (popüler diziler, oyuncu kadrosu & bölümler) ve Jikan + otomatik AniList GraphQL yedeklemeli anime proxy'si; tüm medya türleri için kişisel puan, yorum, favori, izleme listesi ve önbellekli tür/süre istatistikleri.
- **Sosyal Etkileşimler:** Karşılıklı arkadaşlık istekleri, Jaccard tabanlı sinema uyum skoru, toplu sorgulu (N+1'siz) sosyal aktivite akışı (`all` / `friends` / `me`), beğeni ve yorum CRUD, gizli e-posta ve özel izleme listesi koruması.
- **Kişiselleştirilmiş Öneriler:** Kullanıcının en yüksek puan verdiği veya izlediği filmlere göre paralel TMDB benzer/öneri motoru (soğuk başlatma dostu, sıfır ağır ML bağımlılığı).

---

## Proje Yapısı

```text
CineLog/
├── .github/workflows/
│   └── ci.yml                       # GitHub Actions (backend pytest + frontend lint & build)
├── backend/
│   ├── main.py                      # FastAPI uygulaması, lifespan, CORS ve güvenlik başlıkları
│   ├── config.py                    # Pydantic Settings (DB, JWT, CORS, SMTP, TMDB)
│   ├── database.py                  # SQLAlchemy engine, idempotent şema geçişleri & session
│   ├── models.py                    # User, Film (movie/series/anime), Friendship, Like, Comment
│   ├── schemas.py                   # Pydantic v2 istek/yanıt şemaları (UTC Z serileştirme)
│   ├── dependencies/
│   │   └── auth.py                  # Merkezi HTTPBearer get_current_user_id / get_current_user
│   ├── utils/
│   │   ├── security.py              # bcrypt (UTF-8 byte-safe) + JWT yardımcıları
│   │   ├── rate_limit.py            # Hafif kayan pencere IP hız sınırlayıcı
│   │   └── email_utils.py           # Şifre sıfırlama e-posta gönderimi
│   ├── routers/
│   │   ├── auth.py                  # Register, login, refresh, Google OAuth, password reset
│   │   ├── movies.py                # TMDB proxy, çoklu medya listesi, benzer filmler, türler
│   │   ├── users.py                 # Profil, SQL istatistikleri, rozetler, gizlilik koruması
│   │   ├── social/
│   │   │   ├── __init__.py          # Birleşik /api/social router'ı
│   │   │   ├── friends.py           # Arkadaşlık istekleri, durum ve uyum skoru
│   │   │   └── interactions.py      # Sosyal akış, toplu beğeni/yorum sayımı, yorum CRUD
│   │   ├── ai.py                    # Gerçek zamanlı TMDB kişiselleştirilmiş öneri motoru
│   │   └── external.py              # Önbellekli TVMaze & Jikan (+ AniList fallback) proxy'si
│   ├── tests/                       # Tamamen çevrimdışı pytest test paketi (26 test)
│   ├── requirements.txt             # Production Python bağımlılıkları (Vercel)
│   ├── requirements-dev.txt         # Test / geliştirme bağımlılıkları
│   ├── .python-version              # Vercel Python 3.12 runtime sabitlemesi
│   └── vercel.json                  # Vercel Fluid Compute FastAPI yapılandırması
├── frontend/
│   ├── public/
│   │   ├── _redirects               # SPA fallback yönlendirmesi
│   │   ├── placeholder-movie.svg    # Poster yedek görseli
│   │   └── default-avatar.svg       # Avatar yedek görseli
│   ├── src/
│   │   ├── App.tsx                  # GoogleOAuthProvider + RouterProvider
│   │   ├── config.ts                # Ortam bazlı API URL yapılandırması
│   │   ├── hooks/                   # useAuth, useProfile özel React hook'ları
│   │   ├── utils/                   # api.ts (Axios istemcisi & servisler), routes
│   │   └── components/              # Sayfalar, ortak bileşenler ve UI öğeleri
│   └── package.json                 # React 19, Vite 7, Tailwind CSS, Radix UI
└── vercel.json                      # Vercel SPA & /api rewrite yapılandırması
```

---

## Yerel Kurulum

### Gereksinimler
- **Python 3.12+**
- **Node.js 22+** ve **npm**

### 1. Backend Kurulumu (`backend/`)

```bash
cd backend
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1
# macOS / Linux
source venv/bin/activate

pip install -r requirements-dev.txt
```

`backend/.env.example` dosyasını `backend/.env` olarak kopyalayıp değerleri doldurun:

```env
DATABASE_URL=sqlite:///./cinelog.db
SECRET_KEY=guclu-ve-rastgele-bir-anahtar
GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=http://localhost:5173/callback
TMDB_API_KEY=your-tmdb-api-key
ENVIRONMENT=development
# İsteğe bağlı virgülle ayrılmış ek CORS adresleri:
# CORS_ORIGINS=https://example.com,https://staging.example.com
```

Backend sunucusunu başlatın:

```bash
uvicorn main:app --reload
```

- API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### 2. Frontend Kurulumu (`frontend/`)

```bash
cd frontend
npm ci
```

İsteğe bağlı olarak `frontend/.env.local` dosyası oluşturabilirsiniz:

```env
VITE_API_URL=http://127.0.0.1:8000
VITE_GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
```

Geliştirme sunucusunu başlatın:

```bash
npm run dev
```

Frontend varsayılan olarak `http://localhost:5173` adresinde çalışır.

---

## API Özeti

| Modül | Prefix | Başlıca Endpoint'ler |
| :--- | :--- | :--- |
| **Health** | `/` | `GET /`, `GET /health` |
| **Auth** | `/api/auth` | `POST /register`, `POST /login`, `POST /refresh`, `POST /google`, `GET /me`, `POST /logout`, `GET /check-username/{username}`, `GET /check-email/{email}`, `POST /forgot-password`, `POST /reset-password` |
| **Movies** | `/api/movies` | `GET /search`, `GET /popular`, `GET /trending`, `GET /tmdb/{tmdb_id}`, `GET /tmdb/{tmdb_id}/similar`, `GET /tmdb/{tmdb_id}/reviews`, `POST /add`, `GET /my-list`, `PUT /{film_id}`, `DELETE /{film_id}`, `GET /recommend/random`, `GET /my-genres` |
| **Users** | `/api/users` | `GET /me`, `PUT /me`, `GET /me/stats`, `GET /search/{username}`, `GET /{user_id}`, `GET /{user_id}/stats`, `GET /{user_id}/films`, `GET /{user_id}/reviews` |
| **Social** | `/api/social` | `POST /friends/request`, `GET /friends/requests`, `PUT /friends/requests/{id}`, `GET /friends`, `GET /friends/status/{target_user_id}`, `DELETE /friends/{friend_id}`, `GET /compatibility/{friend_id}`, `GET /feed`, `POST /activity/{film_id}/like`, `DELETE /activity/{film_id}/like`, `GET /activity/{film_id}/interactions`, `POST /activity/{film_id}/comment`, `PUT /activity/comment/{comment_id}`, `DELETE /activity/comment/{comment_id}` |
| **AI** | `/api/ai` | `GET /recommendations/user/personalized`, `GET /recommendations/{movie_id}`, `POST /retrain` |
| **External** | `/api/external` | `GET /tv/popular`, `GET /tv/search`, `GET /tv/{show_id}`, `GET /anime/search`, `GET /anime/top`, `GET /anime/{anime_id}/full`, `GET /anime/{anime_id}` |

---

## Test ve CI

### Backend Çevrimdışı Test Paketi
Test paketi in-memory SQLite (yabancı anahtar kısıtları aktif) ve mock'lu dış servisler kullanarak sıfır gerçek ağ çağrısıyla çalışır:

```bash
cd backend
ENVIRONMENT=test DATABASE_URL=sqlite:///./test.db SECRET_KEY=local-test-secret TMDB_API_KEY="" pytest -v
```

### Frontend Lint & Production Build

```bash
cd frontend
npm run lint
npm run build
```

### GitHub Actions CI
`.github/workflows/ci.yml` her `main` push ve pull request'te iki işi paralel olarak çalıştırır:
1. **`backend-tests`**: Python 3.12 üzerinde `pip install -r requirements-dev.txt` ve çevrimdışı `pytest -v`.
2. **`frontend-build`**: Node 22 üzerinde `npm ci`, `npm run lint` ve `npm run build`.

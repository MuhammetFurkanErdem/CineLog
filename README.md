# CineLog

[![CI](https://github.com/MuhammetFurkanErdem/CineLog/actions/workflows/ci.yml/badge.svg)](https://github.com/MuhammetFurkanErdem/CineLog/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-7-646CFF?logo=vite&logoColor=white)](https://vite.dev/)

**CineLog**, sinema, dizi ve anime tutkunları için geliştirilmiş tam kapsamlı (full-stack) bir **medya takip, inceleme, sosyal akış ve yapay zeka destekli öneri platformudur**.

Kullanıcılar izledikleri filmleri puanlayabilir, kişisel incelemeler yazabilir, favori ve izleme listeleri oluşturabilir, arkadaşlarıyla sinema uyum skorlarını karşılaştırabilir, sosyal akışta beğeni/yorum etkileşimine girebilir ve TF-IDF tabanlı içerik öneri motoruyla yeni yapımlar keşfedebilir.

**Canlı Demo:** [https://cinelog-beryl.vercel.app](https://cinelog-beryl.vercel.app)

---

## Mimari Genel Bakış

```mermaid
flowchart LR
    FE["React 19 + Vite Frontend<br/>(Vercel)"]
    AUTH["Centralized JWT Auth<br/>HTTPBearer + bcrypt (UTF-8)"]
    API["FastAPI Routers<br/>(Vercel Fluid Compute)<br/>auth | movies | users | social | ai | external"]
    DB[("Neon PostgreSQL (Prod)<br/>SQLite (Dev / Test)")]
    EXT["External APIs<br/>TMDB | TVMaze | Jikan"]
    AI["TF-IDF + Cosine Similarity<br/>Recommender Engine"]

    FE -- "HTTPS / JSON + Bearer JWT" --> AUTH
    AUTH --> API
    API --> DB
    API --> EXT
    API --> AI
```

### Öne Çıkan Özellikler
- **Kimlik Doğrulama:** E-posta/şifre kayıt & giriş (UTF-8 72-byte güvenli `bcrypt`), Google OAuth 2.0 hesap bağlama, şifre sıfırlama akışı ve merkezi `HTTPBearer` JWT doğrulama katmanı.
- **Film & Medya Yönetimi:** TMDB arama/popüler/trend/detay/izleme platformları, kişisel puan/yorum/favori/izleme listesi (upsert) ve tür istatistikleri.
- **Dizi & Anime Entegrasyonu:** TVMaze (oyuncu kadrosu & bölümler) ve Jikan / MyAnimeList (arama, en iyiler, detaylar).
- **Sosyal Etkileşimler:** Karşılıklı arkadaşlık istekleri, Jaccard tabanlı sinema uyum skoru, sosyal aktivite akışı (`all` / `friends` / `me`), beğeni ve yorum CRUD.
- **AI Öneri Motoru:** `scikit-learn` TF-IDF vektörleştirme ve kosinüs benzerliği ile film bazlı ve kişiselleştirilmiş öneriler.

---

## Proje Yapısı

```text
CineLog/
├── .github/workflows/
│   └── ci.yml                       # GitHub Actions (backend pytest + frontend build)
├── backend/
│   ├── main.py                      # FastAPI uygulaması, lifespan, CORS ve güvenlik başlıkları
│   ├── config.py                    # Pydantic Settings (DB, JWT, CORS, SMTP, TMDB)
│   ├── database.py                  # SQLAlchemy engine & session yönetimi
│   ├── models.py                    # User, Film, Friendship, ActivityLike, ActivityComment
│   ├── schemas.py                   # Pydantic v2 istek/yanıt şemaları
│   ├── dependencies/
│   │   └── auth.py                  # Merkezi HTTPBearer get_current_user_id / get_current_user
│   ├── utils/
│   │   ├── security.py              # bcrypt (UTF-8 byte-safe) + JWT yardımcıları
│   │   └── email_utils.py           # Şifre sıfırlama e-posta gönderimi
│   ├── routers/
│   │   ├── auth.py                  # Register, login, Google OAuth, password reset
│   │   ├── movies.py                # TMDB proxy, kullanıcı film listesi, öneri
│   │   ├── users.py                 # Profil, istatistikler, kullanıcı arama
│   │   ├── social/
│   │   │   ├── __init__.py          # Birleşik /api/social router'ı
│   │   │   ├── friends.py           # Arkadaşlık istekleri, durum ve uyum skoru
│   │   │   └── interactions.py      # Sosyal akış, beğeni ve yorum endpoint'leri
│   │   ├── ai.py                    # TF-IDF & Cosine Similarity öneri endpoint'leri
│   │   └── external.py              # TVMaze & Jikan API endpoint'leri
│   ├── tests/                       # Tamamen çevrimdışı pytest test paketi
│   ├── requirements.txt             # Production Python bağımlılıkları (Vercel)
│   ├── requirements-dev.txt         # Test / geliştirme bağımlılıkları
│   ├── .python-version              # Vercel Python 3.12 runtime sabitlemesi
│   └── vercel.json                  # Vercel Fluid Compute FastAPI yapılandırması
├── frontend/
│   ├── public/
│   │   └── _redirects               # SPA fallback yönlendirmesi
│   ├── src/
│   │   ├── App.tsx                  # GoogleOAuthProvider + RouterProvider
│   │   ├── config.ts                # Ortam bazlı API URL yapılandırması
│   │   ├── hooks/                   # useAuth, useProfile vb. özel React hook'ları
│   │   ├── utils/                   # api.ts (Axios istemcisi & servisler), routes, storage
│   │   └── components/              # Sayfalar ve UI bileşenleri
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
| **Auth** | `/api/auth` | `POST /register`, `POST /login`, `POST /google`, `GET /me`, `POST /logout`, `GET /check-username/{username}`, `GET /check-email/{email}`, `POST /forgot-password`, `POST /reset-password` |
| **Movies** | `/api/movies` | `GET /search`, `GET /popular`, `GET /trending`, `GET /tmdb/{tmdb_id}`, `GET /tmdb/{tmdb_id}/reviews`, `POST /add`, `GET /my-list`, `PUT /{film_id}`, `DELETE /{film_id}`, `GET /recommend/random`, `GET /my-genres` |
| **Users** | `/api/users` | `GET /me`, `PUT /me`, `GET /me/stats`, `GET /search/{username}`, `GET /{user_id}`, `GET /{user_id}/stats`, `GET /{user_id}/films`, `GET /{user_id}/reviews` |
| **Social** | `/api/social` | `POST /friends/request`, `GET /friends/requests`, `PUT /friends/requests/{id}`, `GET /friends`, `GET /friends/status/{target_user_id}`, `DELETE /friends/{friend_id}`, `GET /compatibility/{friend_id}`, `GET /feed`, `POST /activity/{film_id}/like`, `DELETE /activity/{film_id}/like`, `GET /activity/{film_id}/interactions`, `POST /activity/{film_id}/comment`, `PUT /activity/comment/{comment_id}`, `DELETE /activity/comment/{comment_id}` |
| **AI** | `/api/ai` | `GET /recommendations/user/personalized`, `GET /recommendations/{movie_id}`, `POST /retrain` |
| **External** | `/api/external` | `GET /tv/search`, `GET /tv/{show_id}`, `GET /anime/search`, `GET /anime/top`, `GET /anime/{anime_id}` |

---

## Test ve CI

### Backend Çevrimdışı Test Paketi
Test paketi in-memory SQLite (yabancı anahtar kısıtları aktif) ve mock'lu dış servisler kullanarak sıfır gerçek ağ çağrısıyla çalışır:

```bash
cd backend
ENVIRONMENT=test DATABASE_URL=sqlite:///./test.db SECRET_KEY=local-test-secret TMDB_API_KEY="" pytest -v
```

### Frontend Production Build

```bash
cd frontend
npm run build
```

### GitHub Actions CI
`.github/workflows/ci.yml` her `main` push ve pull request'te iki işi paralel olarak çalıştırır:
1. **`backend-tests`**: Python 3.12 üzerinde `pip install -r requirements-dev.txt` ve çevrimdışı `pytest -v`.
2. **`frontend-build`**: Node 22 üzerinde `npm ci` ve `npm run build`.

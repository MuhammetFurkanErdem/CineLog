"""
AI Recommendation Router
Content-Based Filtering using TF-IDF and Cosine Similarity
"""
import asyncio
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException
import httpx
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from sqlalchemy.orm import Session

from config import get_settings
from database import get_db
from dependencies.auth import get_current_user_id
from models import Film

logger = logging.getLogger(__name__)
router = APIRouter()

# Global variables to store the trained model (warm across Fluid Compute requests)
tfidf_matrix = None
tfidf_vectorizer = None
movie_indices: dict[int, int] = {}
movie_data: list[dict] = []
_train_lock = asyncio.Lock()


async def fetch_tmdb_movies_for_training(limit: int = 100) -> list[dict]:
    """
    TMDB API'den popüler filmleri çeker ve training için hazırlar.
    Test ortamında veya TMDB API anahtarı tanımlı değilse ağ çağrısı yapmaz.
    """
    current_settings = get_settings()
    if not current_settings.tmdb_api_key or current_settings.environment == "test":
        return []

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            all_movies: list[dict] = []
            for page in range(1, 6):
                response = await client.get(
                    f"{current_settings.tmdb_base_url}/movie/popular",
                    params={
                        "api_key": current_settings.tmdb_api_key,
                        "page": page,
                        "language": "tr-TR",
                    },
                )
                if response.status_code == 200:
                    data = response.json()
                    all_movies.extend(data.get("results", []))

            return all_movies[:limit]
        except Exception as exc:
            logger.warning("TMDB fetch error during AI training: %s", exc)
            return []


def train_recommendation_model(movies_data: list):
    """
    TF-IDF ve Cosine Similarity kullanarak recommendation modelini eğitir.
    """
    global tfidf_matrix, tfidf_vectorizer, movie_indices, movie_data

    if not movies_data:
        logger.info("No movie data available for AI recommendation training")
        return

    df = pd.DataFrame(movies_data)
    df["overview"] = df["overview"].fillna("")
    df["title"] = df["title"].fillna("")

    genre_map = {
        28: "Aksiyon", 12: "Macera", 16: "Animasyon", 35: "Komedi",
        80: "Suç", 99: "Belgesel", 18: "Drama", 10751: "Aile",
        14: "Fantastik", 36: "Tarih", 27: "Korku", 10402: "Müzik",
        9648: "Gizem", 10749: "Romantik", 878: "Bilim-Kurgu",
        10770: "TV Film", 53: "Gerilim", 10752: "Savaş", 37: "Vahşi Batı",
    }

    df["genres_text"] = df["genre_ids"].apply(
        lambda x: " ".join([genre_map.get(g, "") for g in x])
        if isinstance(x, list)
        else ""
    )

    df["combined_features"] = (
        df["title"]
        + " "
        + df["overview"]
        + " "
        + df["genres_text"]
        + " "
        + df["genres_text"]
    )

    tfidf_vectorizer = TfidfVectorizer(
        max_features=5000,
        stop_words="english",
        ngram_range=(1, 2),
        min_df=1,
    )

    tfidf_matrix = tfidf_vectorizer.fit_transform(df["combined_features"])
    movie_indices = {int(row["id"]): idx for idx, row in df.iterrows()}
    movie_data = movies_data

    logger.info(
        "AI Recommendation Model trained with %d movies (TF-IDF shape: %s)",
        len(movies_data),
        tfidf_matrix.shape,
    )


async def startup_train_model():
    """Modeli TMDB verileriyle eğitir (isteğe bağlı manuel/başlangıç çağrısı için)."""
    logger.info("Initializing AI Recommendation Model...")
    movies = await fetch_tmdb_movies_for_training(limit=200)
    train_recommendation_model(movies)


async def ensure_model_trained() -> bool:
    """Model henüz eğitilmediyse ilk AI isteğinde bir kez (lazy-load) eğitir."""
    if tfidf_matrix is not None and movie_data:
        return True

    async with _train_lock:
        if tfidf_matrix is not None and movie_data:
            return True
        await startup_train_model()
        return tfidf_matrix is not None and bool(movie_data)


@router.get("/recommendations/user/personalized", response_model=List[dict])
async def get_personalized_recommendations(
    limit: int = 20,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """
    Kullanıcının izlediği filmlere göre kişiselleştirilmiş öneriler.
    """
    if not await ensure_model_trained():
        raise HTTPException(
            status_code=503,
            detail="Recommendation model not ready. Please try again later.",
        )

    user_films = (
        db.query(Film)
        .filter(
            Film.user_id == user_id,
            Film.izlendi == True,
            Film.kisisel_puan >= 7.0,
        )
        .order_by(Film.kisisel_puan.desc())
        .limit(10)
        .all()
    )

    if not user_films:
        return sorted(
            movie_data, key=lambda x: x.get("vote_average", 0), reverse=True
        )[:limit]

    recommendation_scores: dict[int, float] = {}

    for user_film in user_films:
        if user_film.tmdb_id not in movie_indices:
            continue

        idx = movie_indices[user_film.tmdb_id]
        cosine_similarities = linear_kernel(
            tfidf_matrix[idx : idx + 1], tfidf_matrix
        ).flatten()

        weight = user_film.kisisel_puan / 10.0

        for i, score in enumerate(cosine_similarities):
            movie = movie_data[i]
            movie_id = movie["id"]

            if movie_id == user_film.tmdb_id:
                continue

            recommendation_scores[movie_id] = (
                recommendation_scores.get(movie_id, 0.0) + score * weight
            )

    sorted_recommendations = sorted(
        recommendation_scores.items(),
        key=lambda x: x[1],
        reverse=True,
    )[:limit]

    recommendations = []
    for movie_id, score in sorted_recommendations:
        movie = next((m for m in movie_data if m["id"] == movie_id), None)
        if movie:
            recommendations.append(
                {
                    "id": movie["id"],
                    "title": movie["title"],
                    "overview": movie.get("overview", ""),
                    "poster_path": movie.get("poster_path"),
                    "vote_average": movie.get("vote_average", 0),
                    "release_date": movie.get("release_date", ""),
                    "recommendation_score": float(score),
                }
            )

    return recommendations


@router.get("/recommendations/{movie_id}", response_model=List[dict])
async def get_movie_recommendations(
    movie_id: int,
    limit: int = 10,
    user_id: int = Depends(get_current_user_id),
):
    """
    Belirli bir filme benzer filmleri önerir (Content-Based Filtering).
    """
    if not await ensure_model_trained():
        raise HTTPException(
            status_code=503,
            detail="Recommendation model not ready. Please try again later.",
        )

    if movie_id not in movie_indices:
        raise HTTPException(
            status_code=404,
            detail="Movie not found in recommendation database",
        )

    idx = movie_indices[movie_id]
    cosine_similarities = linear_kernel(
        tfidf_matrix[idx : idx + 1], tfidf_matrix
    ).flatten()

    similar_indices = cosine_similarities.argsort()[::-1][1 : limit + 1]

    recommendations = []
    for i in similar_indices:
        movie = movie_data[i]
        recommendations.append(
            {
                "id": movie["id"],
                "title": movie["title"],
                "overview": movie.get("overview", ""),
                "poster_path": movie.get("poster_path"),
                "vote_average": movie.get("vote_average", 0),
                "release_date": movie.get("release_date", ""),
                "similarity_score": float(cosine_similarities[i]),
            }
        )

    return recommendations


@router.post("/retrain")
async def retrain_model(user_id: int = Depends(get_current_user_id)):
    """
    Modeli yeniden eğitir.
    """
    logger.info("Retraining AI Recommendation Model (requested by user_id=%d)", user_id)
    movies = await fetch_tmdb_movies_for_training(limit=200)
    train_recommendation_model(movies)

    return {
        "message": "Model successfully retrained",
        "movies_count": len(movie_data),
        "matrix_shape": tfidf_matrix.shape if tfidf_matrix is not None else None,
    }

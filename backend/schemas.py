from datetime import datetime, timezone
import json
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PlainSerializer, field_validator


def _serialize_utc(dt: datetime) -> str:
    """Tüm datetime alanlarını tarayıcı saat dilimi kayması olmaması için UTC 'Z' ile serileştirir."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDatetime = Annotated[datetime, PlainSerializer(_serialize_utc, return_type=str)]
MediaType = Literal["movie", "series", "anime"]


# ==================== USER SCHEMAS ====================


class UserBase(BaseModel):
    """Temel kullanıcı bilgileri"""

    username: str
    email: EmailStr


class UserCreate(UserBase):
    """Kullanıcı oluşturma için schema"""

    google_id: Optional[str] = None
    picture: Optional[str] = None


class UserPublicResponse(BaseModel):
    """Herkese açık kullanıcı profili (e-posta adresi gizli tutulur)."""

    id: int
    username: str
    display_name: Optional[str] = None
    bio: Optional[str] = None
    picture: Optional[str] = None
    created_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)


class UserResponse(UserPublicResponse):
    """Oturum sahibinin kendi profili (e-posta dahil)."""

    email: EmailStr

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    """Kullanıcı profil güncelleme şeması."""

    username: Optional[str] = None
    display_name: Optional[str] = Field(None, max_length=80)
    bio: Optional[str] = Field(None, max_length=500)
    picture: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserStats(BaseModel):
    """Kullanıcı istatistikleri"""

    total_movies: int
    total_series: int
    total_animes: int = 0
    average_rating: Optional[float] = None
    total_watch_time: int  # Dakika cinsinden
    total_reviews: int
    total_followers: int
    total_following: int
    movies_this_month: int
    movies_this_year: int
    series_watching: int
    series_completed: int
    total_watch_hours: int  # Saat cinsinden
    badges: list = []


# ==================== FILM / MEDIA SCHEMAS ====================


class FilmBase(BaseModel):
    """Temel medya bilgileri (film / dizi / anime)"""

    tmdb_id: int
    media_type: MediaType = "movie"
    title: str
    poster_path: Optional[str] = None
    release_date: Optional[str] = None
    overview: Optional[str] = None
    genres: Optional[list[str]] = None
    runtime_minutes: Optional[int] = Field(None, ge=0, le=100000)

    @field_validator("genres", mode="before")
    @classmethod
    def _parse_genres(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [str(g) for g in parsed if str(g).strip()]
            except json.JSONDecodeError:
                return [g.strip() for g in value.split(",") if g.strip()]
            return None
        if isinstance(value, list):
            return [str(g).strip() for g in value if str(g).strip()]
        return None


class FilmCreate(FilmBase):
    """Medya ekleme/upsert şeması"""

    kisisel_puan: Optional[float] = Field(None, ge=0, le=10)
    kisisel_yorum: Optional[str] = None
    izlendi: bool = False
    is_favorite: bool = False
    is_watchlist: bool = False


class FilmUpdate(BaseModel):
    """Medya güncelleme şeması (null gönderilerek puan/yorum temizlenebilir)"""

    kisisel_puan: Optional[float] = Field(None, ge=0, le=10)
    kisisel_yorum: Optional[str] = None
    izlendi: Optional[bool] = None
    is_favorite: Optional[bool] = None
    is_watchlist: Optional[bool] = None
    genres: Optional[list[str]] = None
    runtime_minutes: Optional[int] = Field(None, ge=0, le=100000)


class FilmResponse(FilmBase):
    """Medya response şeması"""

    id: int
    user_id: int
    kisisel_puan: Optional[float] = None
    kisisel_yorum: Optional[str] = None
    izlendi: bool
    is_favorite: bool
    is_watchlist: bool
    izlenme_tarihi: UTCDatetime

    model_config = ConfigDict(from_attributes=True)


# ==================== FRIENDSHIP SCHEMAS ====================


class FriendshipCreate(BaseModel):
    """Arkadaşlık isteği gönderme"""

    friend_id: int


class FriendshipResponse(BaseModel):
    """Arkadaşlık response şeması"""

    id: int
    user_id: int
    friend_id: int
    status: str  # pending, accepted, rejected
    created_at: UTCDatetime
    updated_at: UTCDatetime

    model_config = ConfigDict(from_attributes=True)


class FriendshipUpdate(BaseModel):
    """Arkadaşlık durumu güncelleme"""

    status: str = Field(..., pattern="^(accepted|rejected)$")


class FriendshipWithUser(BaseModel):
    """Kullanıcı bilgisiyle birlikte arkadaşlık isteği"""

    id: int
    user_id: int
    friend_id: int
    status: str
    created_at: UTCDatetime
    user: UserPublicResponse

    model_config = ConfigDict(from_attributes=True)


# ==================== AUTH SCHEMAS ====================


class Token(BaseModel):
    """JWT Token response"""

    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Token içindeki data"""

    user_id: Optional[int] = None
    email: Optional[str] = None


class GoogleAuthRequest(BaseModel):
    """Google OAuth için gelen token"""

    token: str


class RegisterRequest(BaseModel):
    """Kullanıcı kayıt isteği"""

    username: str = Field(..., min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(..., min_length=8)


class LoginRequest(BaseModel):
    """Kullanıcı giriş isteği"""

    username: str
    password: str


class AuthResponse(BaseModel):
    """Giriş/Kayıt başarılı response"""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UsernameCheckResponse(BaseModel):
    """Kullanıcı adı müsaitlik kontrolü"""

    available: bool
    message: str


class ForgotPasswordRequest(BaseModel):
    """Şifre sıfırlama e-posta isteği"""

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Yeni şifre belirleme isteği"""

    token: str
    new_password: str = Field(..., min_length=8)


class MessageResponse(BaseModel):
    """Genel mesaj response'u"""

    message: str


# ==================== SOCIAL SCHEMAS ====================


class CompatibilityScore(BaseModel):
    """İki kullanıcı arasındaki uyum skoru"""

    user1_id: int
    user2_id: int
    common_films: int
    user1_total_films: int
    user2_total_films: int
    compatibility_percentage: float


class FeedItem(BaseModel):
    """Sosyal akış öğesi (etkileşim özetleri gömülü olarak N+1 olmadan döner)."""

    user: UserPublicResponse
    film: FilmResponse
    like_count: int = 0
    comment_count: int = 0
    is_liked_by_me: bool = False
    activity_type: str = "watched"


# ==================== TMDB SCHEMAS ====================


class TMDBMovieSearch(BaseModel):
    """TMDB film arama sonucu"""

    id: int
    title: str
    poster_path: Optional[str] = None
    release_date: Optional[str] = None
    overview: Optional[str] = None
    vote_average: Optional[float] = None


class MovieRecommendation(BaseModel):
    """Film önerisi"""

    source_film: TMDBMovieSearch
    recommended_film: TMDBMovieSearch


# ==================== ACTIVITY SCHEMAS ====================


class ActivityLikeCreate(BaseModel):
    """Aktivite beğeni oluşturma"""

    film_id: int


class ActivityLikeResponse(BaseModel):
    """Aktivite beğeni response"""

    id: int
    user_id: int
    film_id: int
    created_at: UTCDatetime
    user: UserPublicResponse

    model_config = ConfigDict(from_attributes=True)


class ActivityCommentCreate(BaseModel):
    """Aktivite yorum oluşturma"""

    film_id: Optional[int] = None
    content: str


class ActivityCommentUpdate(BaseModel):
    """Aktivite yorum güncelleme"""

    content: str


class ActivityCommentResponse(BaseModel):
    """Aktivite yorum response"""

    id: int
    user_id: int
    film_id: int
    content: str
    created_at: UTCDatetime
    user: UserPublicResponse

    model_config = ConfigDict(from_attributes=True)


class ActivityLikesAndComments(BaseModel):
    """Bir aktivitenin beğeni ve yorum sayıları"""

    like_count: int
    comment_count: int
    is_liked_by_me: bool
    likes: list[ActivityLikeResponse] = []
    comments: list[ActivityCommentResponse] = []

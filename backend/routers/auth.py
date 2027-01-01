import asyncio
from datetime import timedelta
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy import func
from sqlalchemy.orm import Session

from config import get_settings
from database import get_db
from dependencies.auth import get_current_user
from models import User
from schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    GoogleAuthRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    Token,
    UserResponse,
    UsernameCheckResponse,
)
from utils.rate_limit import rate_limit
from utils.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_FORGOT_GENERIC_MESSAGE = (
    "Eğer bu e-posta adresi sistemde kayıtlıysa, şifre sıfırlama bağlantısı gönderilmiştir."
)


def _password_fingerprint(password_hash: str | None) -> str:
    """Şifre değiştirildiğinde eski sıfırlama token'larını geçersiz kılmak için kısa parmak izi."""
    return (password_hash or "")[-12:]


@router.post("/google", response_model=Token, dependencies=[Depends(rate_limit(20, 60, "auth_google"))])
async def google_login(auth_data: GoogleAuthRequest, db: Session = Depends(get_db)):
    """
    Google OAuth ile giriş yapar.
    Google'dan gelen ID token'ı doğrular ve kullanıcıyı sisteme kaydeder/giriş yapar.
    """
    current_settings = get_settings()
    try:
        idinfo = id_token.verify_oauth2_token(
            auth_data.token,
            google_requests.Request(),
            current_settings.google_client_id,
        )

        google_id = idinfo["sub"]
        email = idinfo["email"].strip().lower()
        name = (idinfo.get("name") or "").strip()[:80] or None
        picture = idinfo.get("picture")

        user = db.query(User).filter(User.google_id == google_id).first()

        if not user:
            existing_email_user = (
                db.query(User).filter(func.lower(User.email) == email).first()
            )
            if existing_email_user:
                existing_email_user.google_id = google_id
                if not existing_email_user.picture and picture:
                    existing_email_user.picture = picture
                if not existing_email_user.display_name and name:
                    existing_email_user.display_name = name
                db.commit()
                db.refresh(existing_email_user)
                user = existing_email_user
            else:
                base_username = email.split("@")[0].lower()
                base_username = "".join(
                    c if c.isalnum() or c == "_" else "" for c in base_username
                ) or "user"
                base_username = base_username[:25]

                username = base_username
                counter = 1
                while db.query(User).filter(User.username == username).first():
                    username = f"{base_username}{counter}"
                    counter += 1

                user = User(
                    username=username,
                    display_name=name or username,
                    email=email,
                    google_id=google_id,
                    picture=picture,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
        elif not user.display_name and name:
            user.display_name = name
            db.commit()
            db.refresh(user)

        access_token = create_access_token(
            data={"sub": str(user.id), "email": user.email}
        )

        return {"access_token": access_token, "token_type": "bearer"}

    except ValueError as exc:
        logger.warning("Google token validation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz Google kimlik doğrulama bilgisi",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Google login failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google ile giriş yapılırken bir hata oluştu",
        )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Mevcut kullanıcının bilgilerini döndürür."""
    return current_user


@router.post("/refresh", response_model=Token)
async def refresh_token(current_user: User = Depends(get_current_user)):
    """Geçerli oturum için taze bir JWT access token döndürür."""
    access_token = create_access_token(
        data={"sub": str(current_user.id), "email": current_user.email}
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/logout")
async def logout():
    """Çıkış yapar (Frontend'de token'ı silmek yeterli)."""
    return {"message": "Başarıyla çıkış yapıldı"}


# ==================== REGISTER / LOGIN ENDPOINTS ====================


@router.post("/register", response_model=AuthResponse, dependencies=[Depends(rate_limit(10, 60, "auth_register"))])
async def register(
    register_data: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Yeni kullanıcı kaydı oluşturur."""
    username = register_data.username.lower().strip()
    email = register_data.email.strip().lower()

    if not re.match(r"^[a-z0-9_]+$", username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Kullanıcı adı sadece harf, rakam ve alt çizgi içerebilir",
        )

    existing_username = db.query(User).filter(User.username == username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu kullanıcı adı zaten kullanılıyor",
        )

    existing_email = db.query(User).filter(func.lower(User.email) == email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu email adresi zaten kullanılıyor",
        )

    is_valid, message = validate_password_strength(register_data.password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )

    hashed_password = hash_password(register_data.password)

    new_user = User(
        username=username,
        display_name=username,
        email=email,
        password_hash=hashed_password,
        picture=f"https://api.dicebear.com/7.x/avataaars/svg?seed={username}",
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    access_token = create_access_token(
        data={"sub": str(new_user.id), "email": new_user.email}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": new_user,
    }


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit(15, 60, "auth_login"))])
async def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
):
    """Kullanıcı adı veya e-posta ve şifre ile giriş yapar."""
    identifier = login_data.username.strip().lower()

    user = (
        db.query(User)
        .filter(
            (User.username == identifier) | (func.lower(User.email) == identifier)
        )
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı adı veya şifre hatalı",
        )

    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bu hesap Google ile oluşturulmuş. Lütfen Google ile giriş yapın.",
        )

    if not verify_password(login_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı adı veya şifre hatalı",
        )

    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user,
    }


@router.get("/check-username/{username}", response_model=UsernameCheckResponse)
async def check_username(
    username: str,
    db: Session = Depends(get_db),
):
    """Kullanıcı adı müsaitlik kontrolü (real-time)."""
    username = username.lower().strip()

    if len(username) < 3:
        return {
            "available": False,
            "message": "Kullanıcı adı en az 3 karakter olmalıdır",
        }

    if len(username) > 30:
        return {
            "available": False,
            "message": "Kullanıcı adı en fazla 30 karakter olabilir",
        }

    if not all(c.isalnum() or c == "_" for c in username):
        return {
            "available": False,
            "message": "Kullanıcı adı sadece harf, rakam ve alt çizgi içerebilir",
        }

    existing = db.query(User).filter(User.username == username).first()

    if existing:
        return {
            "available": False,
            "message": "Bu kullanıcı adı zaten kullanılıyor",
        }

    return {
        "available": True,
        "message": "Kullanıcı adı müsait",
    }


@router.get("/check-email/{email}")
async def check_email(
    email: str,
    db: Session = Depends(get_db),
):
    """Email müsaitlik kontrolü."""
    normalized_email = email.strip().lower()
    existing = db.query(User).filter(func.lower(User.email) == normalized_email).first()

    if existing:
        return {
            "available": False,
            "message": "Bu email adresi zaten kullanılıyor",
        }

    return {
        "available": True,
        "message": "Email adresi müsait",
    }


@router.post("/forgot-password", response_model=MessageResponse, dependencies=[Depends(rate_limit(5, 60, "auth_forgot"))])
async def forgot_password(
    data: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    Şifre sıfırlama e-postası gönderir.
    Email enumeration'ı engellemek için tüm durumlarda aynı yanıtı döndürür.
    """
    normalized_email = data.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == normalized_email).first()

    if not user or not user.password_hash:
        return {"message": _FORGOT_GENERIC_MESSAGE}

    reset_token = create_access_token(
        data={
            "sub": str(user.id),
            "type": "reset_password",
            "pwh": _password_fingerprint(user.password_hash),
        },
        expires_delta=timedelta(minutes=15),
    )

    from utils.email_utils import send_reset_password_email

    success = await asyncio.to_thread(send_reset_password_email, user.email, reset_token)
    if not success:
        logger.warning("Şifre sıfırlama e-postası gönderilemedi (user_id=%d)", user.id)

    return {"message": _FORGOT_GENERIC_MESSAGE}


@router.post("/reset-password", response_model=MessageResponse, dependencies=[Depends(rate_limit(10, 60, "auth_reset"))])
async def reset_password(
    data: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    """Kullanıcının şifresini tek kullanımlık sıfırlama token'ı ile günceller."""
    payload = decode_access_token(data.token)
    if not payload or payload.get("type") != "reset_password":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz veya süresi dolmuş sıfırlama bağlantısı",
        )

    sub = payload.get("sub")
    if sub is None or isinstance(sub, bool):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz veya süresi dolmuş sıfırlama bağlantısı",
        )

    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz veya süresi dolmuş sıfırlama bağlantısı",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kullanıcı bulunamadı",
        )

    # Tek kullanımlık doğrulama: şifre değiştikten sonra aynı token tekrar kullanılamaz
    token_pwh = payload.get("pwh")
    if token_pwh is not None and token_pwh != _password_fingerprint(user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu şifre sıfırlama bağlantısı daha önce kullanılmış veya geçersiz",
        )

    is_valid, message = validate_password_strength(data.new_password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )

    user.password_hash = hash_password(data.new_password)
    db.commit()

    return {
        "message": "Şifreniz başarıyla sıfırlandı. Yeni şifrenizle giriş yapabilirsiniz."
    }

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
from utils.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/google", response_model=Token)
async def google_login(auth_data: GoogleAuthRequest, db: Session = Depends(get_db)):
    """
    Google OAuth ile giriş yapar.
    Google'dan gelen ID token'ı doğrular ve kullanıcıyı sisteme kaydeder/giriş yapar.
    """
    current_settings = get_settings()
    try:
        # Google ID token'ı doğrula
        idinfo = id_token.verify_oauth2_token(
            auth_data.token,
            google_requests.Request(),
            current_settings.google_client_id,
        )

        # Google'dan gelen bilgileri al ve normalize et
        google_id = idinfo["sub"]
        email = idinfo["email"].strip().lower()
        picture = idinfo.get("picture")

        # Kullanıcıyı önce google_id ile ara
        user = db.query(User).filter(User.google_id == google_id).first()

        if not user:
            # Aynı email ile kayıtlı mevcut kullanıcı varsa Google hesabını bağla
            existing_email_user = (
                db.query(User).filter(func.lower(User.email) == email).first()
            )
            if existing_email_user:
                existing_email_user.google_id = google_id
                if not existing_email_user.picture and picture:
                    existing_email_user.picture = picture
                db.commit()
                db.refresh(existing_email_user)
                user = existing_email_user
            else:
                # Benzersiz username oluştur
                base_username = email.split("@")[0].lower()
                base_username = "".join(
                    c if c.isalnum() or c == "_" else "" for c in base_username
                ) or "user"

                username = base_username
                counter = 1
                while db.query(User).filter(User.username == username).first():
                    username = f"{base_username}{counter}"
                    counter += 1

                # Yeni kullanıcı oluştur
                user = User(
                    username=username,
                    email=email,
                    google_id=google_id,
                    picture=picture,
                )
                db.add(user)
                db.commit()
                db.refresh(user)

        # JWT token oluştur
        access_token = create_access_token(
            data={"sub": str(user.id), "email": user.email}
        )

        return {"access_token": access_token, "token_type": "bearer"}

    except ValueError as exc:
        logger.warning("Google token validation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Geçersiz Google token: {exc}",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Google login failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Giriş hatası: {exc}",
        )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Mevcut kullanıcının bilgilerini döndürür.
    Header'da Bearer token ile gönderilmelidir.
    """
    return current_user


@router.post("/logout")
async def logout():
    """
    Çıkış yapar (Frontend'de token'ı silmek yeterli).
    """
    return {"message": "Başarıyla çıkış yapıldı"}


# ==================== REGISTER / LOGIN ENDPOINTS ====================


@router.post("/register", response_model=AuthResponse)
async def register(
    register_data: RegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Yeni kullanıcı kaydı oluşturur.
    """
    username = register_data.username.lower().strip()
    email = register_data.email.strip().lower()

    # Username sadece harf, rakam ve alt çizgi içerebilir
    if not re.match(r"^[a-z0-9_]+$", username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Kullanıcı adı sadece harf, rakam ve alt çizgi içerebilir",
        )

    # Username müsaitlik kontrolü
    existing_username = db.query(User).filter(User.username == username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu kullanıcı adı zaten kullanılıyor",
        )

    # Email müsaitlik kontrolü (case-insensitive)
    existing_email = db.query(User).filter(func.lower(User.email) == email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu email adresi zaten kullanılıyor",
        )

    # Şifre gücü kontrolü
    is_valid, message = validate_password_strength(register_data.password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )

    # Şifreyi hash'le
    hashed_password = hash_password(register_data.password)

    # Yeni kullanıcı oluştur
    new_user = User(
        username=username,
        email=email,
        password_hash=hashed_password,
        picture=f"https://api.dicebear.com/7.x/avataaars/svg?seed={username}",
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # JWT token oluştur
    access_token = create_access_token(
        data={"sub": str(new_user.id), "email": new_user.email}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": new_user,
    }


@router.post("/login", response_model=AuthResponse)
async def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
):
    """
    Kullanıcı adı ve şifre ile giriş yapar.
    """
    identifier = login_data.username.strip().lower()

    # Kullanıcıyı bul (username veya email ile)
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

    # Şifre kontrolü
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

    # JWT token oluştur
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
    """
    Kullanıcı adı müsaitlik kontrolü (real-time).
    """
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
    """
    Email müsaitlik kontrolü.
    """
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


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    data: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    Şifre sıfırlama e-postası gönderir.
    Güvenlik için, e-posta bulunamasa bile aynı başarılı mesajı döndürür (Email enumeration'ı engellemek için).
    """
    normalized_email = data.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == normalized_email).first()

    if not user:
        return {
            "message": "Eğer bu e-posta adresi sistemde kayıtlıysa, şifre sıfırlama bağlantısı gönderilmiştir."
        }

    if not user.password_hash:
        return {
            "message": "Bu hesap Google ile oluşturulmuş. Şifre sıfırlamak yerine Google ile giriş yapabilirsiniz."
        }

    # 15 dakikalık şifre sıfırlama token'ı oluştur
    reset_token = create_access_token(
        data={"sub": str(user.id), "type": "reset_password"},
        expires_delta=timedelta(minutes=15),
    )

    # E-posta gönder
    from utils.email_utils import send_reset_password_email

    success = send_reset_password_email(user.email, reset_token)

    if not success:
        logger.warning("Şifre sıfırlama e-postası gönderilemedi: %s", user.email)

    return {
        "message": "Eğer bu e-posta adresi sistemde kayıtlıysa, şifre sıfırlama bağlantısı gönderilmiştir."
    }


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    data: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    Kullanıcının şifresini yeni şifre ile günceller.
    """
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

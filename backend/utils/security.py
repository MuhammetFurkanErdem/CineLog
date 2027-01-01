"""
Security utilities for password hashing, verification, and JWT token management.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from config import get_settings

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

_BCRYPT_MAX_BYTES = 72


def _truncate_password_bytes(password: str) -> bytes:
    """bcrypt 72-byte limitine uygun olarak UTF-8 byte bazlı kırpma yapar."""
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    """Şifreyi bcrypt ile hash'ler (UTF-8 72-byte güvenli kırpma)."""
    return pwd_context.hash(_truncate_password_bytes(password))


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Düz metin şifreyi kayıtlı hash ile doğrular."""
    return pwd_context.verify(_truncate_password_bytes(plain_password), hashed_password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Merkezi JWT access token oluşturucu."""
    settings = get_settings()
    to_encode = data.copy()

    if expires_delta is not None:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)

    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> Optional[dict]:
    """JWT token'ı doğrular ve payload dict'ini döndürür; geçersizse None döner."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except JWTError:
        return None


def verify_token(token: str) -> Optional[int]:
    """JWT access token'ı doğrular ve kullanıcı ID'sini güvenli biçimde int olarak döndürür."""
    payload = decode_access_token(token)
    if not payload:
        return None

    # Şifre sıfırlama token'ları normal access token olarak kullanılamaz
    if payload.get("type") == "reset_password":
        return None

    sub = payload.get("sub")
    if sub is None or isinstance(sub, bool):
        return None

    try:
        return int(sub)
    except (TypeError, ValueError):
        return None


def validate_password_strength(password: str) -> tuple[bool, str]:
    """
    Şifre gücünü kontrol eder.
    Returns: (is_valid, message)
    """
    if len(password) < 8:
        return False, "Şifre en az 8 karakter olmalıdır"

    if not any(c.isupper() for c in password):
        return False, "Şifre en az bir büyük harf içermelidir"

    if not any(c.islower() for c in password):
        return False, "Şifre en az bir küçük harf içermelidir"

    if not any(c.isdigit() for c in password):
        return False, "Şifre en az bir rakam içermelidir"

    return True, "Şifre uygun"

"""
Centralized FastAPI authentication dependencies.
Uses HTTPBearer(auto_error=False) so Swagger UI shows the Authorize lock
while missing/invalid credentials consistently return 401 Unauthorized.
"""
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from database import get_db
from models import User
from utils.security import verify_token

bearer_scheme = HTTPBearer(auto_error=False)

_AUTH_HEADERS = {"WWW-Authenticate": "Bearer"}


async def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> int:
    """Bearer token'ı doğrular ve mevcut kullanıcının int ID'sini döndürür."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token bulunamadı veya geçersiz authentication scheme",
            headers=_AUTH_HEADERS,
        )

    user_id = verify_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz veya süresi dolmuş token",
            headers=_AUTH_HEADERS,
        )

    return user_id


async def get_optional_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[int]:
    """Geçerli Bearer token varsa kullanıcı ID'sini, yoksa None döndürür (gizlilik kontrolleri için)."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        return None
    return verify_token(credentials.credentials)


async def get_current_user(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> User:
    """Mevcut oturum açmış kullanıcı modelini döndürür."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı bulunamadı",
            headers=_AUTH_HEADERS,
        )
    return user

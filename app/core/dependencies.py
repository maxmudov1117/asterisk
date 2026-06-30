import secrets

from fastapi import Depends, HTTPException, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_db

http_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(http_bearer),
    db: AsyncSession = Depends(get_db),
):
    from app.crud.user import user_crud

    token = credentials.credentials
    username = decode_access_token(token)

    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token noto'g'ri yoki muddati o'tgan",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await user_crud.get_by_username(db, username)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Foydalanuvchi topilmadi")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Foydalanuvchi bloklangan")

    return user


async def get_current_admin(current_user=Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin huquqi talab etiladi")
    return current_user


async def verify_agi_key(
    credentials: HTTPAuthorizationCredentials = Security(http_bearer),
):
    """
    Asterisk AGI skripti uchun servis autentifikatsiyasi.

    AGI JWT emas, balki statik AGI_API_KEY yuboradi. `secrets.compare_digest`
    timing-attack ga qarshi xavfsiz solishtirish.
    """
    if not secrets.compare_digest(credentials.credentials, settings.AGI_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="AGI kaliti noto'g'ri",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return True

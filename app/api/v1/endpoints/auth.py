from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.dependencies import get_current_admin
from app.db.session import get_db
from app.crud.user import user_crud
from app.schemas.auth import TokenResponse, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=TokenResponse, summary="Login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    user = await user_crud.authenticate(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username yoki parol noto'g'ri",
        )
    token = create_access_token(subject=user.username)
    return TokenResponse(access_token=token)


@router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Yangi foydalanuvchi yaratish (faqat admin)",
)
async def create_user(
    obj_in: UserCreate,
    db: AsyncSession = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    existing = await user_crud.get_by_username(db, obj_in.username)
    if existing:
        raise HTTPException(status_code=400, detail="Bu username band")
    return await user_crud.create(db, obj_in)

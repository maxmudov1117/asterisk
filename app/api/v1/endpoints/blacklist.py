from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.crud.blacklist import blacklist_crud
from app.schemas.blacklist import BlacklistCreate, BlacklistOut

router = APIRouter(prefix="/blacklist", tags=["Blacklist"])


@router.get("/", response_model=List[BlacklistOut], summary="Blacklist ro'yxati")
async def list_blacklist(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    return await blacklist_crud.get_all(db, skip=skip, limit=limit)


@router.post(
    "/",
    response_model=BlacklistOut,
    status_code=status.HTTP_201_CREATED,
    summary="Raqam qo'shish",
)
async def add_to_blacklist(
    obj_in: BlacklistCreate,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    return await blacklist_crud.create(db, obj_in)


@router.delete("/{phone}", summary="Raqam o'chirish")
async def remove_from_blacklist(
    phone: str,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    obj = await blacklist_crud.delete(db, phone)
    if not obj:
        raise HTTPException(status_code=404, detail="Raqam blacklistda yo'q")
    return {"message": f"{phone} blacklistdan o'chirildi"}

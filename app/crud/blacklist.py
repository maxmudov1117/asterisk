from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.blacklist import Blacklist
from app.schemas.blacklist import BlacklistCreate


class BlacklistCRUD:
    async def get_all(self, db: AsyncSession, skip: int = 0, limit: int = 100) -> list[Blacklist]:
        result = await db.execute(select(Blacklist).offset(skip).limit(limit))
        return result.scalars().all()

    async def get_by_phone(self, db: AsyncSession, phone: str) -> Blacklist | None:
        result = await db.execute(select(Blacklist).where(Blacklist.phone == phone))
        return result.scalar_one_or_none()

    async def create(self, db: AsyncSession, obj_in: BlacklistCreate) -> Blacklist:
        existing = await self.get_by_phone(db, obj_in.phone)
        if existing:
            return existing
        obj = Blacklist(phone=obj_in.phone, reason=obj_in.reason)
        db.add(obj)
        await db.commit()
        await db.refresh(obj)
        return obj

    async def delete(self, db: AsyncSession, phone: str) -> Blacklist | None:
        obj = await self.get_by_phone(db, phone)
        if obj:
            await db.delete(obj)
            await db.commit()
        return obj


blacklist_crud = BlacklistCRUD()

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.campaign import Campaign
from app.models.call import Call
from app.models.enums import CampaignStatus, CallStatus
from app.schemas.campaign import CampaignCreate, CampaignUpdate


class CampaignCRUD:
    async def get_all(self, db: AsyncSession, skip: int = 0, limit: int = 100) -> list[Campaign]:
        result = await db.execute(select(Campaign).offset(skip).limit(limit))
        return result.scalars().all()

    async def get_by_id(self, db: AsyncSession, campaign_id: int) -> Campaign | None:
        result = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
        return result.scalar_one_or_none()

    async def create(self, db: AsyncSession, obj_in: CampaignCreate) -> Campaign:
        campaign = Campaign(**obj_in.model_dump())
        db.add(campaign)
        await db.commit()
        await db.refresh(campaign)
        return campaign

    async def update(self, db: AsyncSession, campaign: Campaign, obj_in: CampaignUpdate) -> Campaign:
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(campaign, field, value)
        await db.commit()
        await db.refresh(campaign)
        return campaign

    async def set_status(self, db: AsyncSession, campaign: Campaign, status: CampaignStatus) -> Campaign:
        campaign.status = status
        await db.commit()
        await db.refresh(campaign)
        return campaign

    async def delete(self, db: AsyncSession, campaign: Campaign) -> None:
        await db.delete(campaign)
        await db.commit()

    async def get_with_stats(self, db: AsyncSession, campaign_id: int) -> Campaign | None:
        """Kampaniya + qo'ng'iroq statistikasi."""
        campaign = await self.get_by_id(db, campaign_id)
        if not campaign:
            return None

        total_r = await db.execute(
            select(func.count(Call.id)).where(Call.campaign_id == campaign_id)
        )
        answered_r = await db.execute(
            select(func.count(Call.id)).where(
                Call.campaign_id == campaign_id,
                Call.status == CallStatus.answered,
            )
        )
        total = total_r.scalar() or 0
        answered = answered_r.scalar() or 0

        # Virtual atributlar (model maydonlari emas — faqat sxema uchun)
        campaign.total_calls = total
        campaign.answered_calls = answered
        campaign.answer_rate = round((answered / total * 100) if total else 0.0, 2)
        return campaign


campaign_crud = CampaignCRUD()

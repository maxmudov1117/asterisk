from datetime import date
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.call import Call
from app.models.enums import CallStatus


class CallCRUD:
    async def get_by_id(self, db: AsyncSession, call_id: int) -> Call | None:
        result = await db.execute(select(Call).where(Call.id == call_id))
        return result.scalar_one_or_none()

    async def get_all(
        self,
        db: AsyncSession,
        campaign_id: Optional[int] = None,
        status: Optional[CallStatus] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Call]:
        query = select(Call)
        if campaign_id is not None:
            query = query.where(Call.campaign_id == campaign_id)
        if status is not None:
            query = query.where(Call.status == status)
        query = query.offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_stats(
        self,
        db: AsyncSession,
        campaign_id: Optional[int] = None,
    ) -> dict:
        def count_query(st: CallStatus):
            q = select(func.count(Call.id)).where(Call.status == st)
            if campaign_id:
                q = q.where(Call.campaign_id == campaign_id)
            return q

        base_q = select(func.count(Call.id))
        if campaign_id:
            base_q = base_q.where(Call.campaign_id == campaign_id)

        total = (await db.execute(base_q)).scalar() or 0
        answered = (await db.execute(count_query(CallStatus.answered))).scalar() or 0
        no_answer = (await db.execute(count_query(CallStatus.no_answer))).scalar() or 0
        busy = (await db.execute(count_query(CallStatus.busy))).scalar() or 0
        failed = (await db.execute(count_query(CallStatus.failed))).scalar() or 0
        blacklisted = (await db.execute(count_query(CallStatus.blacklisted))).scalar() or 0
        pending = (await db.execute(count_query(CallStatus.pending))).scalar() or 0

        return {
            "total": total,
            "answered": answered,
            "no_answer": no_answer,
            "busy": busy,
            "failed": failed,
            "blacklisted": blacklisted,
            "pending": pending,
            "answer_rate": round((answered / total * 100) if total else 0.0, 2),
        }

    async def get_daily_stats(self, db: AsyncSession, target_date: date) -> dict:
        result = await db.execute(
            select(Call.status, func.count(Call.id))
            .where(func.date(Call.created_at) == target_date)
            .group_by(Call.status)
        )
        rows = result.all()
        data = {row[0]: row[1] for row in rows}
        total = sum(data.values())
        answered = data.get(CallStatus.answered, 0)
        return {
            "date": str(target_date),
            "total_calls": total,
            "answered": answered,
            "success_rate": round((answered / total * 100) if total else 0.0, 2),
            "peak_hour": None,
        }


call_crud = CallCRUD()

import io
from datetime import date
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.crud.call import call_crud
from app.models.call import Call
from app.models.campaign import Campaign
from app.models.enums import CallStatus
from app.schemas.report import OverallStats, CampaignStats, DailyReport

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/stats", response_model=OverallStats, summary="Umumiy statistika")
async def overall_stats(
    campaign_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    data = await call_crud.get_stats(db, campaign_id=campaign_id)
    return OverallStats(**data)


@router.get("/campaigns", response_model=List[CampaignStats], summary="Kampaniyalar bo'yicha")
async def campaigns_stats(
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    result = await db.execute(
        select(
            Campaign.id,
            Campaign.name,
            func.count(Call.id).label("total"),
            func.sum(
                (Call.status == CallStatus.answered).cast(type_=__import__("sqlalchemy").Integer)
            ).label("answered"),
        )
        .outerjoin(Call, Call.campaign_id == Campaign.id)
        .group_by(Campaign.id, Campaign.name)
    )
    rows = result.all()
    stats = []
    for row in rows:
        total = row[2] or 0
        answered = row[3] or 0
        stats.append(
            CampaignStats(
                campaign_id=row[0],
                campaign_name=row[1],
                total_calls=total,
                answered=answered,
                answer_rate=round((answered / total * 100) if total else 0.0, 2),
            )
        )
    return stats


@router.get("/daily", response_model=DailyReport, summary="Kunlik hisobot")
async def daily_report(
    target_date: date = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    if not target_date:
        target_date = date.today()
    data = await call_crud.get_daily_stats(db, target_date)
    return DailyReport(**data)


@router.get("/export/excel", summary="Excel eksport")
async def export_excel(
    campaign_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    query = select(
        Call.id,
        Call.phone,
        Call.status,
        Call.duration,
        Call.attempt_count,
        Call.ivr_response,
        Call.created_at,
        Campaign.name.label("campaign_name"),
    ).join(Campaign, Call.campaign_id == Campaign.id)

    if campaign_id:
        query = query.where(Call.campaign_id == campaign_id)

    result = await db.execute(query)
    rows = result.all()

    df = pd.DataFrame(
        [
            {
                "ID": r[0],
                "Telefon": r[1],
                "Status": r[2],
                "Davomiylik (s)": r[3],
                "Urinishlar": r[4],
                "IVR javob": r[5],
                "Sana": r[6],
                "Kampaniya": r[7],
            }
            for r in rows
        ]
    )

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Qo'ng'iroqlar")
    buf.seek(0)

    filename = f"calls_{date.today()}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/export/csv", summary="CSV eksport")
async def export_csv(
    campaign_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    calls = await call_crud.get_all(db, campaign_id=campaign_id, limit=100_000)

    buf = io.StringIO()
    buf.write("id,phone,status,duration,attempt_count,created_at\n")
    for c in calls:
        buf.write(f"{c.id},{c.phone},{c.status},{c.duration},{c.attempt_count},{c.created_at}\n")
    buf.seek(0)

    filename = f"calls_{date.today()}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.crud.campaign import campaign_crud
from app.services.asterisk import asterisk_service
from app.services.call_manager import call_manager
from app.models.enums import CampaignStatus
from app.schemas.campaign import CampaignCreate, CampaignUpdate, CampaignOut

router = APIRouter(prefix="/campaigns", tags=["Campaigns"])


# ── Yordamchi ──────────────────────────────────────────────────────────────

async def _get_campaign_or_404(campaign_id: int, db: AsyncSession):
    campaign = await campaign_crud.get_by_id(db, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Kampaniya topilmadi")
    return campaign


# ── CRUD ───────────────────────────────────────────────────────────────────

@router.get("/", response_model=List[CampaignOut], summary="Barcha kampaniyalar")
async def list_campaigns(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    return await campaign_crud.get_all(db, skip=skip, limit=limit)


@router.get("/{campaign_id}", response_model=CampaignOut, summary="Kampaniya + statistika")
async def get_campaign(
    campaign_id: int,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await campaign_crud.get_with_stats(db, campaign_id)
    return campaign


@router.post(
    "/",
    response_model=CampaignOut,
    status_code=status.HTTP_201_CREATED,
    summary="Kampaniya yaratish",
)
async def create_campaign(
    name: str = Form(...),
    schedule_start: str = Form("09:00"),
    schedule_end: str = Form("20:00"),
    max_retries: int = Form(3),
    retry_time: int = Form(60),
    wait_time: int = Form(30),
    audio_file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    obj_in = CampaignCreate(
        name=name,
        schedule_start=schedule_start,
        schedule_end=schedule_end,
        max_retries=max_retries,
        retry_time=retry_time,
        wait_time=wait_time,
    )
    campaign = await campaign_crud.create(db, obj_in)

    if audio_file and audio_file.filename:
        content = await audio_file.read()
        try:
            audio_path = await asterisk_service.save_audio(content, audio_file.filename)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        campaign.audio_file = audio_path
        await db.commit()
        await db.refresh(campaign)

    return campaign


@router.put("/{campaign_id}", response_model=CampaignOut, summary="Kampaniya yangilash")
async def update_campaign(
    campaign_id: int,
    obj_in: CampaignUpdate,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await _get_campaign_or_404(campaign_id, db)
    return await campaign_crud.update(db, campaign, obj_in)


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT, summary="O'chirish")
async def delete_campaign(
    campaign_id: int,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await _get_campaign_or_404(campaign_id, db)
    await campaign_crud.delete(db, campaign)


# ── Audio yuklash ──────────────────────────────────────────────────────────

@router.post("/{campaign_id}/audio", summary="Audio yuklash / almashtirish")
async def upload_audio(
    campaign_id: int,
    audio_file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await _get_campaign_or_404(campaign_id, db)
    content = await audio_file.read()
    try:
        audio_path = await asterisk_service.save_audio(content, audio_file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    campaign.audio_file = audio_path
    await db.commit()
    await db.refresh(campaign)
    return {"message": "Audio yuklandi", "audio_file": audio_path}


# ── Start / Stop ───────────────────────────────────────────────────────────

@router.post("/{campaign_id}/start", summary="Kampaniyani boshlash")
async def start_campaign(
    campaign_id: int,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await _get_campaign_or_404(campaign_id, db)

    if campaign.status == CampaignStatus.active:
        raise HTTPException(status_code=400, detail="Kampaniya allaqachon faol")
    if not campaign.audio_file:
        raise HTTPException(status_code=400, detail="Avval audio yuklang")
    if not asterisk_service.is_within_schedule(campaign.schedule_start, campaign.schedule_end):
        raise HTTPException(
            status_code=400,
            detail=f"Qo'ng'iroq vaqti: {campaign.schedule_start} – {campaign.schedule_end}",
        )

    await campaign_crud.set_status(db, campaign, CampaignStatus.active)

    # Barcha pending calllar uchun .call fayl yaratish
    result = await call_manager.start_campaign(db, campaign)

    return {
        "message": "Kampaniya boshlandi",
        "campaign_id": campaign_id,
        **result,
    }


@router.post("/{campaign_id}/stop", summary="Kampaniyani to'xtatish")
async def stop_campaign(
    campaign_id: int,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await _get_campaign_or_404(campaign_id, db)

    await campaign_crud.set_status(db, campaign, CampaignStatus.paused)
    result = await call_manager.stop_campaign(db, campaign)

    return {
        "message": "Kampaniya to'xtatildi",
        "campaign_id": campaign_id,
        **result,
    }


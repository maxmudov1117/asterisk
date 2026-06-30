import csv
import io
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, verify_agi_key
from app.db.session import get_db
from app.crud.call import call_crud
from app.crud.campaign import campaign_crud
from app.services.call_manager import call_manager
from app.models.enums import CallStatus
from app.schemas.call import (
    CallCreate,
    PhonesBulkCreate,
    CallStatusUpdate,
    CallOut,
    normalize_phone,
)

router = APIRouter(prefix="/calls", tags=["Calls"])


async def _get_call_or_404(call_id: int, db: AsyncSession):
    call = await call_crud.get_by_id(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Qo'ng'iroq topilmadi")
    return call


async def _get_campaign_or_404(campaign_id: int, db: AsyncSession):
    campaign = await campaign_crud.get_by_id(db, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Kampaniya topilmadi")
    return campaign


# ── Ro'yxat ────────────────────────────────────────────────────────────────

@router.get("/", response_model=List[CallOut], summary="Qo'ng'iroqlar ro'yxati")
async def list_calls(
    campaign_id: Optional[int] = None,
    status: Optional[CallStatus] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    return await call_crud.get_all(db, campaign_id=campaign_id, status=status, skip=skip, limit=limit)


@router.get("/{call_id}", response_model=CallOut, summary="Bitta qo'ng'iroq")
async def get_call(
    call_id: int,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    return await _get_call_or_404(call_id, db)


# ── Qo'shish ───────────────────────────────────────────────────────────────

@router.post(
    "/",
    response_model=CallOut,
    status_code=status.HTTP_201_CREATED,
    summary="Bitta raqam qo'shish",
)
async def add_call(
    obj_in: CallCreate,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    """
    Raqam qo'shish.
    - Kampaniya active + jadval ichida bo'lsa → darhol .call fayl yaratiladi
    - Aks holda → pending, kampaniya start da ishga tushadi
    """
    campaign = await _get_campaign_or_404(obj_in.campaign_id, db)
    return await call_manager.add_call(db, phone=obj_in.phone, campaign=campaign)


@router.post("/bulk", status_code=status.HTTP_201_CREATED, summary="Ko'p raqam qo'shish")
async def add_bulk(
    obj_in: PhonesBulkCreate,
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    campaign = await _get_campaign_or_404(obj_in.campaign_id, db)
    result = await call_manager.add_bulk(db, phones=obj_in.phones, campaign=campaign)
    return {"message": "Raqamlar qo'shildi", **result}


@router.post("/import-csv", status_code=status.HTTP_201_CREATED, summary="CSV dan import")
async def import_csv(
    campaign_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _user=Depends(get_current_user),
):
    """
    CSV fayl formati (birinchi ustun — telefon raqam):
    ```
    phone
    +998901234567
    +998901234568
    ```
    """
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Faqat .csv fayl qabul qilinadi")

    campaign = await _get_campaign_or_404(campaign_id, db)

    content = await file.read()
    try:
        text = content.decode("utf-8-sig")  # BOM ni ham qo'llab-quvvatlaydi
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV fayl UTF-8 formatida bo'lishi kerak")

    reader = csv.reader(io.StringIO(text))

    raw_count = 0
    phones: list[str] = []
    for row in reader:
        if not row:
            continue
        cell = row[0].strip()
        if cell.lower() in ("phone", "telefon", ""):  # header skip
            continue
        raw_count += 1
        try:
            phones.append(normalize_phone(cell))
        except ValueError:
            continue  # noto'g'ri raqamni o'tkazib yuboramiz

    if not phones:
        raise HTTPException(status_code=400, detail="CSV da yaroqli raqam topilmadi")

    result = await call_manager.add_bulk(db, phones=phones, campaign=campaign)
    return {
        "message": "Import tugadi",
        "in_file": raw_count,
        "invalid": raw_count - len(phones),
        **result,
    }


# ── Asterisk AGI callback ──────────────────────────────────────────────────

@router.patch(
    "/{call_id}/result",
    response_model=CallOut,
    summary="Qo'ng'iroq natijasi (Asterisk AGI callback)",
)
async def call_result(
    call_id: int,
    obj_in: CallStatusUpdate,
    db: AsyncSession = Depends(get_db),
    _agi=Depends(verify_agi_key),
):
    """
    Bu endpoint Asterisk AGI skripti tomonidan chaqiriladi.
    Qo'ng'iroq tugagach natijani (status, davomiylik, IVR tugmasi) DB ga yozadi.

    Autentifikatsiya: JWT emas, balki AGI_API_KEY (Bearer).
    """
    call = await _get_call_or_404(call_id, db)
    return await call_manager.record_result(
        db,
        call=call,
        status=obj_in.status,
        duration=obj_in.duration,
        ivr_response=obj_in.ivr_response,
    )

"""
CallScheduler — fonda ishlovchi qo'ng'iroq dvigateli (retry engine).

Vazifasi (har `SCHEDULER_INTERVAL` soniyada):
  1. Active + jadval ichidagi kampaniyalarning `pending` calllariga .call fayl yaratish
  2. Javobsiz / band / xato calllarni `retry_time` o'tgach qayta qo'ng'iroq qilish
     (faqat `attempt_count < max_retries` bo'lsa)
  3. Boshqa ish qolmagan kampaniyani `completed` holatiga o'tkazish

Bu uvicorn jarayonining ichida asyncio task sifatida ishlaydi —
qo'shimcha Celery worker talab qilinmaydi.
"""

import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select, and_, or_, func

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.call import Call
from app.models.campaign import Campaign
from app.models.enums import CallStatus, CampaignStatus
from app.services.asterisk import asterisk_service


# Qayta urinish mumkin bo'lgan holatlar
RETRYABLE = (CallStatus.no_answer, CallStatus.busy, CallStatus.failed)
# Yana "ishlanishi" mumkin bo'lgan holatlar (kampaniya tugamagan deb hisoblanadi)
ACTIVE_STATES = (CallStatus.pending, CallStatus.calling)


class CallScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    # ------------------------------------------------------------------ #
    #  Hayot sikli                                                        #
    # ------------------------------------------------------------------ #

    async def start(self) -> None:
        if self._task is not None:
            return
        self._stopping.clear()
        self._task = asyncio.create_task(self._run_loop())
        print(f"⏱  Scheduler ishga tushdi (har {settings.SCHEDULER_INTERVAL}s)")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stopping.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None
        print("⏱  Scheduler to'xtatildi")

    async def _run_loop(self) -> None:
        while not self._stopping.is_set():
            try:
                await self.tick()
            except Exception as e:  # bitta tick xato bersa, loop to'xtamasin
                print(f"[scheduler] xato: {e!r}")
            try:
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=settings.SCHEDULER_INTERVAL
                )
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------------ #
    #  Bitta sikl                                                         #
    # ------------------------------------------------------------------ #

    async def tick(self) -> None:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Campaign).where(Campaign.status == CampaignStatus.active)
            )
            campaigns = result.scalars().all()
            for campaign in campaigns:
                await self._process_campaign(db, campaign)

    async def _process_campaign(self, db, campaign: Campaign) -> None:
        if not campaign.audio_file:
            return

        within_schedule = asterisk_service.is_within_schedule(
            campaign.schedule_start, campaign.schedule_end
        )

        if within_schedule:
            await self._dial_pending(db, campaign)
            await self._dial_retries(db, campaign)

        await self._maybe_complete(db, campaign)

    # ── pending → calling ────────────────────────────────────────────
    async def _dial_pending(self, db, campaign: Campaign) -> None:
        result = await db.execute(
            select(Call).where(
                and_(
                    Call.campaign_id == campaign.id,
                    Call.status == CallStatus.pending,
                    Call.attempt_count < campaign.max_retries,
                )
            )
        )
        for call in result.scalars().all():
            await self._create_call_file(db, campaign, call)

    # ── no_answer/busy/failed → calling (retry_time o'tgach) ─────────
    async def _dial_retries(self, db, campaign: Campaign) -> None:
        threshold = datetime.utcnow() - timedelta(seconds=campaign.retry_time)
        result = await db.execute(
            select(Call).where(
                and_(
                    Call.campaign_id == campaign.id,
                    Call.status.in_(RETRYABLE),
                    Call.attempt_count < campaign.max_retries,
                    or_(Call.last_attempt.is_(None), Call.last_attempt <= threshold),
                )
            )
        )
        for call in result.scalars().all():
            await self._create_call_file(db, campaign, call)

    async def _create_call_file(self, db, campaign: Campaign, call: Call) -> None:
        try:
            call_file = await asterisk_service.create_call_file(
                phone=call.phone,
                audio_file=campaign.audio_file,
                call_id=call.id,
                max_retries=campaign.max_retries,
                retry_time=campaign.retry_time,
                wait_time=campaign.wait_time,
            )
            call.status = CallStatus.calling
            call.call_file_path = call_file
        except Exception as e:
            print(f"[scheduler] call {call.id} uchun .call fayl xato: {e!r}")
            call.status = CallStatus.failed
            call.attempt_count += 1
            call.last_attempt = datetime.utcnow()
        await db.commit()

    # ── Kampaniya tugashi ────────────────────────────────────────────
    async def _maybe_complete(self, db, campaign: Campaign) -> None:
        """
        Boshqa ish qolmasa kampaniyani completed qiladi.
        Ish bor deb hisoblanadi:
          - pending/calling statusdagi call, yoki
          - retryable status + attempt_count < max_retries
        """
        remaining_q = select(func.count(Call.id)).where(
            and_(
                Call.campaign_id == campaign.id,
                or_(
                    Call.status.in_(ACTIVE_STATES),
                    and_(
                        Call.status.in_(RETRYABLE),
                        Call.attempt_count < campaign.max_retries,
                    ),
                ),
            )
        )
        total_q = select(func.count(Call.id)).where(Call.campaign_id == campaign.id)

        remaining = (await db.execute(remaining_q)).scalar() or 0
        total = (await db.execute(total_q)).scalar() or 0

        # Hech qanday call yo'q bo'lsa kampaniyani tugatmaymiz (hali raqam qo'shilmagan)
        if total > 0 and remaining == 0:
            campaign.status = CampaignStatus.completed
            await db.commit()
            print(f"✅ Kampaniya #{campaign.id} tugadi (completed)")


call_scheduler = CallScheduler()

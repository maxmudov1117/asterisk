"""
CallManager — qo'ng'iroq hayot sikli (lifecycle) boshqaruvchi.

Javobgarlik:
  - Raqam qo'shilganda blacklist tekshirish
  - Kampaniya active bo'lsa — darhol .call fayl yaratish
  - Kampaniya start/stop qilganda barcha calllarni boshqarish
  - Qo'ng'iroq natijasini (status, duration, ivr) DB ga yozish
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.models.call import Call
from app.models.blacklist import Blacklist
from app.models.campaign import Campaign
from app.models.enums import CallStatus, CampaignStatus
from app.services.asterisk import asterisk_service


class CallManager:

    # ------------------------------------------------------------------ #
    #  Raqam qo'shish                                                     #
    # ------------------------------------------------------------------ #

    async def add_call(
        self,
        db: AsyncSession,
        phone: str,
        campaign: Campaign,
    ) -> Call:
        """
        Bitta raqam qo'shish.

        Mantiq:
          1. Blacklistda bor → status=blacklisted, .call fayl yaratilmaydi
          2. Kampaniya active + jadval ichida → darhol .call fayl yaratiladi
          3. Kampaniya draft/paused → status=pending, keyinchalik start da ishga tushadi
        """
        # 1. Blacklist tekshirish
        bl = await db.execute(select(Blacklist).where(Blacklist.phone == phone))
        is_blacklisted = bl.scalar_one_or_none() is not None

        call = Call(
            phone=phone,
            campaign_id=campaign.id,
            status=CallStatus.blacklisted if is_blacklisted else CallStatus.pending,
        )
        db.add(call)
        await db.flush()  # id olish uchun (commit qilmasdan)

        # 2. Darhol qo'ng'iroq qilish sharti
        if (
            not is_blacklisted
            and campaign.status == CampaignStatus.active
            and campaign.audio_file
            and asterisk_service.is_within_schedule(campaign.schedule_start, campaign.schedule_end)
        ):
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

        await db.commit()
        await db.refresh(call)
        return call

    async def add_bulk(
        self,
        db: AsyncSession,
        phones: list[str],
        campaign: Campaign,
    ) -> dict:
        """
        Ko'p raqam qo'shish.
        Qaytaradi: {"added": N, "blacklisted": M, "total": K}
        """
        # Blacklist ro'yxatini bir marta olish (N+1 muammosidan qochish)
        bl_result = await db.execute(select(Blacklist.phone))
        blacklisted_phones = set(bl_result.scalars().all())

        is_active = (
            campaign.status == CampaignStatus.active
            and campaign.audio_file
            and asterisk_service.is_within_schedule(campaign.schedule_start, campaign.schedule_end)
        )

        added = 0
        blacklisted = 0

        for phone in phones:
            if not phone:
                continue

            if phone in blacklisted_phones:
                call = Call(phone=phone, campaign_id=campaign.id, status=CallStatus.blacklisted)
                db.add(call)
                blacklisted += 1
                continue

            call = Call(phone=phone, campaign_id=campaign.id, status=CallStatus.pending)
            db.add(call)
            await db.flush()

            if is_active:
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

            added += 1

        await db.commit()
        return {"added": added, "blacklisted": blacklisted, "total": added + blacklisted}

    # ------------------------------------------------------------------ #
    #  Kampaniya start / stop                                             #
    # ------------------------------------------------------------------ #

    async def start_campaign(self, db: AsyncSession, campaign: Campaign) -> dict:
        """
        Barcha pending calllar uchun .call fayl yaratadi.
        Qaytaradi: {"started": N, "skipped": M}
        """
        result = await db.execute(
            select(Call).where(
                and_(
                    Call.campaign_id == campaign.id,
                    Call.status == CallStatus.pending,
                    Call.attempt_count < campaign.max_retries,
                )
            )
        )
        pending_calls = result.scalars().all()

        started = 0
        skipped = 0

        for call in pending_calls:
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
                started += 1
            except Exception:
                call.status = CallStatus.failed
                skipped += 1

        await db.commit()
        return {"started": started, "skipped": skipped}

    async def stop_campaign(self, db: AsyncSession, campaign: Campaign) -> dict:
        """
        Barcha calling statusdagi calllarning .call faylini o'chiradi.
        """
        result = await db.execute(
            select(Call).where(
                and_(
                    Call.campaign_id == campaign.id,
                    Call.status == CallStatus.calling,
                )
            )
        )
        calling_calls = result.scalars().all()

        stopped = 0
        for call in calling_calls:
            await asterisk_service.cancel_call_file(call.call_file_path)
            call.status = CallStatus.pending   # qaytadan pending — keyingi start da ishlaydi
            call.call_file_path = None
            stopped += 1

        await db.commit()
        return {"stopped": stopped}

    # ------------------------------------------------------------------ #
    #  Natija yozish (Asterisk AGI callback)                              #
    # ------------------------------------------------------------------ #

    async def record_result(
        self,
        db: AsyncSession,
        call: Call,
        status: CallStatus,
        duration: float = 0.0,
        ivr_response: str | None = None,
    ) -> Call:
        """
        Qo'ng'iroq natijasini DB ga yozish.
        Bu metod Asterisk AGI callback endpointidan chaqiriladi.
        """
        from datetime import datetime

        call.status = status
        call.duration = duration
        call.ivr_response = ivr_response
        call.attempt_count += 1
        call.last_attempt = datetime.utcnow()
        call.call_file_path = None   # fayl allaqachon spool dan o'chirilgan

        await db.commit()
        await db.refresh(call)
        return call


call_manager = CallManager()

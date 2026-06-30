"""Scheduler retry + completion engine'ni alohida tekshirish."""
import os
import tempfile
import asyncio
from datetime import datetime, timedelta

_tmp = tempfile.mkdtemp(prefix="autocall_sched_")
os.environ.update(
    DATABASE_URL="sqlite+aiosqlite:///" + os.path.join(_tmp, "t.db"),
    SECRET_KEY="t", AGI_API_KEY="k",
    ASTERISK_SPOOL_DIR=os.path.join(_tmp, "spool"),
    ASTERISK_SOUNDS_DIR=os.path.join(_tmp, "sounds"),
)

from sqlalchemy import select, func
from app.db.session import create_all_tables, AsyncSessionLocal
from app.models.campaign import Campaign
from app.models.call import Call
from app.models.enums import CampaignStatus, CallStatus
from app.services.scheduler import call_scheduler

FAIL = []
def check(name, cond):
    print(f"  {'✅' if cond else '❌'} {name}")
    if not cond: FAIL.append(name)


async def main():
    await create_all_tables()
    async with AsyncSessionLocal() as db:
        camp = Campaign(
            name="sched", status=CampaignStatus.active, audio_file="/x/a.wav",
            schedule_start="00:00", schedule_end="23:59",
            max_retries=2, retry_time=60, wait_time=30,
        )
        db.add(camp)
        await db.commit(); await db.refresh(camp)
        call = Call(phone="+998901234567", campaign_id=camp.id, status=CallStatus.pending)
        db.add(call); await db.commit(); await db.refresh(call)
        cid, call_id = camp.id, call.id

    print("── 1. pending → calling (.call yaratiladi) ──")
    await call_scheduler.tick()
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        check("call became calling", c.status == CallStatus.calling)
        check(".call file path set", bool(c.call_file_path))

    print("── 2. no_answer + eski last_attempt → qayta dial ──")
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        c.status = CallStatus.no_answer
        c.attempt_count = 1                      # < max_retries(2)
        c.last_attempt = datetime.utcnow() - timedelta(seconds=120)  # retry_time(60) o'tgan
        await db.commit()
    await call_scheduler.tick()
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        check("retried (no_answer → calling)", c.status == CallStatus.calling)

    print("── 3. retry_time o'tmagan → qayta dial QILINMAYDI ──")
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        c.status = CallStatus.busy
        c.attempt_count = 1
        c.last_attempt = datetime.utcnow()       # hozirgina
        await db.commit()
    await call_scheduler.tick()
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        check("not retried too soon (still busy)", c.status == CallStatus.busy)

    print("── 4. max_retries tugagan → qayta dial QILINMAYDI ──")
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        c.status = CallStatus.failed
        c.attempt_count = 2                      # == max_retries
        c.last_attempt = datetime.utcnow() - timedelta(seconds=120)
        await db.commit()
    await call_scheduler.tick()
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        check("exhausted retries stays failed", c.status == CallStatus.failed)

    print("── 5. boshqa ish yo'q → kampaniya completed ──")
    async with AsyncSessionLocal() as db:
        c = await db.get(Call, call_id)
        c.status = CallStatus.answered          # terminal
        await db.commit()
    await call_scheduler.tick()
    async with AsyncSessionLocal() as db:
        camp = await db.get(Campaign, cid)
        check("campaign completed", camp.status == CampaignStatus.completed)


asyncio.run(main())
print("\n" + ("❌ FAIL: " + str(FAIL) if FAIL else "🎉 SCHEDULER TESTLARI O'TDI"))
raise SystemExit(1 if FAIL else 0)

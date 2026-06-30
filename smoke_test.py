"""
End-to-end smoke test — Asterisk va Postgres'siz.

- SQLite (aiosqlite) ishlatiladi
- ASTERISK_SPOOL_DIR / SOUNDS_DIR vaqtinchalik papkaga yo'naltiriladi
- TestClient lifespan'ni (jadval yaratish, admin, scheduler) ishga tushiradi
"""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="autocall_test_")
os.environ.update(
    DATABASE_URL="sqlite+aiosqlite:///" + os.path.join(_tmp, "test.db"),
    SECRET_KEY="test-secret-key",
    AGI_API_KEY="test-agi-key",
    ASTERISK_SPOOL_DIR=os.path.join(_tmp, "spool"),
    ASTERISK_SOUNDS_DIR=os.path.join(_tmp, "sounds"),
    SCHEDULER_INTERVAL="2",
    CORS_ORIGINS="*",
)

from fastapi.testclient import TestClient
from main import app

PASS, FAIL = [], []


def check(name, cond):
    (PASS if cond else FAIL).append(name)
    print(f"  {'✅' if cond else '❌'} {name}")


with TestClient(app) as c:
    print("\n── Health ──")
    check("GET /health", c.get("/health").json() == {"status": "ok"})
    check("GET /", c.get("/").status_code == 200)

    print("\n── Auth ──")
    r = c.post("/api/v1/auth/login", data={"username": "admin", "password": "admin123"})
    check("login admin", r.status_code == 200 and "access_token" in r.json())
    token = r.json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}

    check("login wrong pass → 401",
          c.post("/api/v1/auth/login", data={"username": "admin", "password": "x"}).status_code == 401)
    check("protected route without token → 403/401",
          c.get("/api/v1/campaigns/").status_code in (401, 403))

    print("\n── Campaign ──")
    r = c.post("/api/v1/campaigns/", headers=H,
               data={"name": "Test kampaniya", "schedule_start": "00:00", "schedule_end": "23:59"})
    check("create campaign", r.status_code == 201)
    cid = r.json()["id"]
    check("campaign status draft", r.json()["status"] == "draft")

    # audio yuklash (fake .wav)
    r = c.post(f"/api/v1/campaigns/{cid}/audio", headers=H,
               files={"audio_file": ("hello.wav", b"RIFFfakewav", "audio/wav")})
    check("upload audio", r.status_code == 200 and r.json()["audio_file"].endswith(".wav"))

    # noto'g'ri format
    r = c.post(f"/api/v1/campaigns/{cid}/audio", headers=H,
               files={"audio_file": ("bad.txt", b"x", "text/plain")})
    check("upload bad audio → 400", r.status_code == 400)

    print("\n── Phone validation / injection ──")
    r = c.post("/api/v1/calls/", headers=H, json={"campaign_id": cid, "phone": "+998 90 123-45-67"})
    check("add valid phone (normalized)", r.status_code == 201 and r.json()["phone"] == "+998901234567")

    r = c.post("/api/v1/calls/", headers=H,
               json={"campaign_id": cid, "phone": "123\nApplication: System(rm -rf /)"})
    check("injection phone → 422 rejected", r.status_code == 422)

    print("\n── Bulk + blacklist ──")
    c.post("/api/v1/blacklist/", headers=H, json={"phone": "+998900000000", "reason": "test"})
    r = c.post("/api/v1/calls/bulk", headers=H, json={
        "campaign_id": cid,
        "phones": ["+998901111111", "+998902222222", "+998900000000", "garbage!!!", ""],
    })
    j = r.json()
    check("bulk added=2 blacklisted=1", j.get("added") == 2 and j.get("blacklisted") == 1)

    print("\n── CSV import ──")
    csv_body = "phone\n+998903333333\n+998904444444\nnot-a-number\n"
    r = c.post(f"/api/v1/calls/import-csv?campaign_id={cid}", headers=H,
               files={"file": ("nums.csv", csv_body.encode(), "text/csv")})
    j = r.json()
    check("csv import added=2 invalid=1", j.get("added") == 2 and j.get("invalid") == 1)

    print("\n── Start campaign → .call files ──")
    r = c.post(f"/api/v1/campaigns/{cid}/start", headers=H)
    check("start campaign", r.status_code == 200)
    spool = os.environ["ASTERISK_SPOOL_DIR"]
    files = os.listdir(spool) if os.path.isdir(spool) else []
    check("call files created in spool", len(files) >= 5)
    # .call fayl mazmuni xavfsizligi
    if files:
        sample = open(os.path.join(spool, files[0])).read()
        check(".call file well-formed (Channel + CALL_ID)",
              "Channel: SIP/trunk/+998" in sample and "Setvar: CALL_ID=" in sample)
        check(".call file has no injected directive", "Application: System" not in sample)

    print("\n── AGI callback auth ──")
    # bitta calling call topamiz
    calls = c.get(f"/api/v1/calls/?campaign_id={cid}&status=calling", headers=H).json()
    call_id = calls[0]["id"]
    # noto'g'ri kalit → 401
    r = c.patch(f"/api/v1/calls/{call_id}/result",
                headers={"Authorization": "Bearer wrong-key"},
                json={"status": "answered", "duration": 12.5})
    check("AGI wrong key → 401", r.status_code == 401)
    # user JWT ham AGI endpointga yaramaydi
    r = c.patch(f"/api/v1/calls/{call_id}/result", headers=H,
                json={"status": "answered", "duration": 12.5})
    check("AGI with user JWT → 401", r.status_code == 401)
    # to'g'ri AGI kalit → 200
    r = c.patch(f"/api/v1/calls/{call_id}/result",
                headers={"Authorization": "Bearer test-agi-key"},
                json={"status": "answered", "duration": 12.5, "ivr_response": "1"})
    check("AGI correct key → 200", r.status_code == 200 and r.json()["status"] == "answered")
    check("result recorded (duration, attempt)", r.json()["duration"] == 12.5 and r.json()["attempt_count"] == 1)

    print("\n── Reports ──")
    r = c.get(f"/api/v1/reports/stats?campaign_id={cid}", headers=H)
    check("overall stats", r.status_code == 200 and r.json()["answered"] == 1)
    check("campaigns stats", c.get("/api/v1/reports/campaigns", headers=H).status_code == 200)
    check("daily report", c.get("/api/v1/reports/daily", headers=H).status_code == 200)
    r = c.get(f"/api/v1/reports/export/csv?campaign_id={cid}", headers=H)
    check("csv export", r.status_code == 200 and r.content.startswith(b"id,phone"))
    r = c.get(f"/api/v1/reports/export/excel?campaign_id={cid}", headers=H)
    check("excel export", r.status_code == 200 and len(r.content) > 100)

    print("\n── Stop campaign ──")
    r = c.post(f"/api/v1/campaigns/{cid}/stop", headers=H)
    check("stop campaign", r.status_code == 200)

print(f"\n{'='*50}\nPASS: {len(PASS)}   FAIL: {len(FAIL)}")
if FAIL:
    print("FAILED:", FAIL)
    raise SystemExit(1)
print("🎉 BARCHA TESTLAR O'TDI")

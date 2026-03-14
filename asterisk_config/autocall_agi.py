#!/usr/bin/env python3
"""
AutoCall AGI skripti.
Joylashuv: /var/lib/asterisk/agi-bin/autocall_agi.py

Qo'ng'iroq tugagach Asterisk bu skriptni chaqiradi.
Skript natijani FastAPI ga yuboradi.

IVR javob kodlari:
  1       → operator bilan bog'lanish
  2       → qayta qo'ng'iroq
  timeout → 5 soniya ichida tugma bosilmadi
  hangup  → qo'ng'iroq tashlandi
"""

import sys
import json
import urllib.request
import urllib.error

# ── Sozlamalar ────────────────────────────────────────────
API_BASE = "http://127.0.0.1:8000/api/v1"
API_TOKEN = "ASTERISK_AGI_TOKEN"   # .env dan o'zgartiring

# Asterisk status → CallStatus mapping
STATUS_MAP = {
    "ANSWERED":  "answered",
    "NO ANSWER": "no_answer",
    "BUSY":      "busy",
    "FAILED":    "failed",
    "1":         "answered",
    "2":         "answered",
    "timeout":   "no_answer",
    "hangup":    "no_answer",
}


def read_agi_env() -> dict:
    """AGI o'zgaruvchilarini stdin dan o'qish."""
    env = {}
    while True:
        line = sys.stdin.readline().strip()
        if not line:
            break
        if ": " in line:
            key, val = line.split(": ", 1)
            env[key] = val
    return env


def send_result(call_id: str, status: str, ivr_response: str | None, duration: float) -> bool:
    """FastAPI PATCH /calls/{id}/result endpointiga natija yuborish."""
    url = f"{API_BASE}/calls/{call_id}/result"
    payload = json.dumps({
        "status": status,
        "duration": duration,
        "ivr_response": ivr_response,
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        method="PATCH",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_TOKEN}",
        },
    )
    try:
        urllib.request.urlopen(req, timeout=5)
        return True
    except urllib.error.URLError as e:
        sys.stderr.write(f"[AGI] API xato: {e}\n")
        return False


def main():
    agi_env = read_agi_env()

    # sys.argv: [script, call_id, ivr_key]
    call_id = sys.argv[1] if len(sys.argv) > 1 else agi_env.get("agi_arg_1", "")
    ivr_key = sys.argv[2] if len(sys.argv) > 2 else agi_env.get("agi_arg_2", "")

    # Asterisk DIALSTATUS → bizning status
    dial_status = agi_env.get("agi_dialstatus", "FAILED").upper()
    raw_status = ivr_key if ivr_key else dial_status
    status = STATUS_MAP.get(raw_status, "failed")

    # Davomiylik
    try:
        duration = float(agi_env.get("agi_calleridname", "0"))
    except ValueError:
        duration = 0.0

    ivr_response = ivr_key if ivr_key not in ("", "timeout", "hangup") else None

    if call_id:
        ok = send_result(call_id, status, ivr_response, duration)
        sys.stderr.write(f"[AGI] call_id={call_id} status={status} sent={ok}\n")

    # AGI protokoli — muvaffaqiyatli javob
    print("200 result=0")
    sys.stdout.flush()


if __name__ == "__main__":
    main()

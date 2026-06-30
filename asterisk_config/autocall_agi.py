#!/usr/bin/env python3
"""
AutoCall AGI skripti.
Joylashuv: /var/lib/asterisk/agi-bin/autocall_agi.py

Bu skript `h` (hangup) handler'dan chaqiriladi va qo'ng'iroq natijasini
FastAPI ga yuboradi.

Argumentlar (dialplan'dan):
  argv[1] = CALL_ID
  argv[2] = IVR_KEY      (bosilgan tugma yoki bo'sh)
  argv[3] = ANSWEREDTIME (javob berilgan vaqt, soniyada; "0" bo'lishi mumkin)

Sozlamalar environment'dan o'qiladi (Asterisk env yoki /etc/default):
  AUTOCALL_API_BASE  (default: http://127.0.0.1:8000/api/v1)
  AUTOCALL_AGI_KEY   (FastAPI dagi AGI_API_KEY bilan bir xil bo'lishi shart)
"""

import os
import sys
import json
import urllib.request
import urllib.error

# ── Sozlamalar ────────────────────────────────────────────
# Tartib: /etc/autocall/agi.env fayli → environment → default.
AGI_ENV_FILE = "/etc/autocall/agi.env"


def _load_env_file(path: str) -> dict:
    cfg = {}
    try:
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return cfg


_file_cfg = _load_env_file(AGI_ENV_FILE)


def _conf(key: str, default: str) -> str:
    return os.environ.get(key) or _file_cfg.get(key, default)


API_BASE = _conf("AUTOCALL_API_BASE", "http://127.0.0.1:8000/api/v1")
API_TOKEN = _conf("AUTOCALL_AGI_KEY", "change-me-agi-key")

# IVR tugma → CallStatus
IVR_MAP = {
    "1": "answered",   # operator so'radi
    "2": "answered",   # qayta qo'ng'iroq so'radi
}

# Asterisk DIALSTATUS → CallStatus
DIALSTATUS_MAP = {
    "ANSWER":     "answered",
    "ANSWERED":   "answered",
    "NOANSWER":   "no_answer",
    "NO ANSWER":  "no_answer",
    "BUSY":       "busy",
    "CONGESTION": "failed",
    "CHANUNAVAIL": "failed",
    "FAILED":     "failed",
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


def send_result(call_id: str, status: str, ivr_response, duration: float) -> bool:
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


def _arg(idx: int, default: str = "") -> str:
    return sys.argv[idx] if len(sys.argv) > idx else default


def main():
    agi_env = read_agi_env()

    call_id = _arg(1) or agi_env.get("agi_arg_1", "")
    ivr_key = _arg(2) or agi_env.get("agi_arg_2", "")
    answered_raw = _arg(3) or agi_env.get("agi_arg_3", "0")

    # Davomiylik — ANSWEREDTIME (soniya)
    try:
        duration = float(answered_raw or 0)
    except ValueError:
        duration = 0.0

    # Status aniqlash:
    #   1) IVR tugma bosilgan bo'lsa → answered
    #   2) DIALSTATUS aniq bo'lsa → o'sha
    #   3) javob berilgan vaqt > 0 bo'lsa → answered
    #   4) aks holda → no_answer
    dial_status = agi_env.get("agi_dialstatus", "").upper()
    if ivr_key in IVR_MAP:
        status = IVR_MAP[ivr_key]
    elif dial_status in DIALSTATUS_MAP:
        status = DIALSTATUS_MAP[dial_status]
    elif duration > 0:
        status = "answered"
    else:
        status = "no_answer"

    ivr_response = ivr_key if ivr_key in IVR_MAP else None

    if call_id:
        ok = send_result(call_id, status, ivr_response, duration)
        sys.stderr.write(
            f"[AGI] call_id={call_id} status={status} dur={duration} sent={ok}\n"
        )

    # AGI protokoli — muvaffaqiyatli javob
    print("200 result=0")
    sys.stdout.flush()


if __name__ == "__main__":
    main()

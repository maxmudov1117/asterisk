"""
Asterisk .call fayl servisi.

Qanday ishlaydi:
  1. FastAPI .call fayl yaratadi → /tmp/ ga yozadi
  2. Atomic rename bilan /var/spool/asterisk/outgoing/ ga ko'chiradi
  3. Asterisk papkadagi .call faylni o'qib avtomatik qo'ng'iroq qiladi
  4. Qo'ng'iroq tugagach AGI script natijani FastAPI ga yuboradi
"""

import os
import re
import uuid
from datetime import datetime

import aiofiles

from app.core.config import settings


ALLOWED_AUDIO_EXTENSIONS = {"wav", "gsm", "ulaw", "alaw", "mp3"}

# Defense-in-depth: .call faylga faqat xavfsiz raqam yoziladi.
_SAFE_PHONE_RE = re.compile(r"^\+?\d{7,15}$")


class AsteriskService:

    def __init__(self) -> None:
        self.spool_dir = settings.ASTERISK_SPOOL_DIR
        self.sounds_dir = settings.ASTERISK_SOUNDS_DIR
        self.trunk = settings.ASTERISK_SIP_TRUNK

    # ------------------------------------------------------------------ #
    #  .call fayl                                                          #
    # ------------------------------------------------------------------ #

    def _render_call_file(
        self,
        phone: str,
        audio_file: str,
        call_id: int,
        max_retries: int,
        retry_time: int,
        wait_time: int,
    ) -> str:
        """
        Asterisk .call fayl matnini qaytaradi.

        audio_file — to'liq yo'l, masalan:
            /var/lib/asterisk/sounds/autocall/abc.wav
        Asterisk Playback uchun kengaytmasiz, sounds/ dan keyin:
            autocall/abc
        """
        # XAVFSIZLIK: raqamni .call faylga yozishdan oldin qat'iy tekshirish.
        # Bu newline/injection orqali Application: System kabi direktivalar
        # qo'shilishining oldini oladi.
        if not _SAFE_PHONE_RE.match(phone):
            raise ValueError(f"Xavfsiz bo'lmagan telefon raqami: {phone!r}")

        # Asterisk sounds bazaviy papkasidan keyin keladigan qism, kengaytmasiz
        sounds_base = "/var/lib/asterisk/sounds/"
        if audio_file.startswith(sounds_base):
            sound_path = audio_file[len(sounds_base):].rsplit(".", 1)[0]
        else:
            sound_path = audio_file.rsplit(".", 1)[0]

        return (
            f"Channel: {self.trunk}/{phone}\n"
            f"MaxRetries: {max_retries}\n"
            f"RetryTime: {retry_time}\n"
            f"WaitTime: {wait_time}\n"
            f"Context: autocall\n"
            f"Extension: s\n"
            f"Priority: 1\n"
            f"Setvar: CALL_ID={call_id}\n"
            f"Setvar: AUDIO_FILE={sound_path}\n"
            f"CallerID: AutoCall <0000>\n"
        )

    async def create_call_file(
        self,
        phone: str,
        audio_file: str,
        call_id: int,
        max_retries: int = 3,
        retry_time: int = 60,
        wait_time: int = 30,
    ) -> str:
        """
        .call faylni yaratib spool papkasiga ko'chiradi.
        Qaytaradi: .call fayl yo'li (call_file_path DB ga saqlanadi).

        Nima uchun temp → rename?
          Asterisk to'liq yozilmagan faylni o'qib qolmasligi uchun.
          rename() — bir xil filesystem ichida atomic operatsiya.

        MUHIM: temp faylni spool papkasining O'ZIDA yaratamiz. Aks holda
        (masalan /tmp da) spool boshqa mount/volume bo'lsa, rename
        "Invalid cross-device link" (EXDEV) xatosini beradi. Temp nom
        ".call" bilan tugamaydi, shuning uchun Asterisk uni o'qimaydi.
        """
        os.makedirs(self.spool_dir, exist_ok=True)

        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        token = uuid.uuid4().hex[:6]
        filename = f"call_{call_id}_{ts}_{token}.call"
        final_path = os.path.join(self.spool_dir, filename)
        tmp_path = os.path.join(self.spool_dir, f".{filename}.tmp")

        content = self._render_call_file(
            phone=phone,
            audio_file=audio_file,
            call_id=call_id,
            max_retries=max_retries,
            retry_time=retry_time,
            wait_time=wait_time,
        )

        # Avval spool ichidagi vaqtinchalik faylga yoz (Asterisk .call emas deb e'tibor bermaydi)
        async with aiofiles.open(tmp_path, "w") as fh:
            await fh.write(content)

        # Keyin atomic rename → yakuniy .call nomiga (bir xil FS, EXDEV bo'lmaydi)
        os.rename(tmp_path, final_path)

        return final_path

    async def cancel_call_file(self, call_file_path: str) -> bool:
        """Hali boshlanmagan qo'ng'iroq faylini o'chirish."""
        if call_file_path and os.path.exists(call_file_path):
            os.remove(call_file_path)
            return True
        return False

    # ------------------------------------------------------------------ #
    #  Audio fayl                                                          #
    # ------------------------------------------------------------------ #

    async def save_audio(self, file_bytes: bytes, original_filename: str) -> str:
        """
        Audio faylni Asterisk sounds papkasiga saqlaydi.
        Qaytaradi: to'liq fayl yo'li.
        """
        ext = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            raise ValueError(
                f"Audio format noto'g'ri. Ruxsat etilgan: {', '.join(ALLOWED_AUDIO_EXTENSIONS)}"
            )

        os.makedirs(self.sounds_dir, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.{ext}"
        path = os.path.join(self.sounds_dir, filename)

        async with aiofiles.open(path, "wb") as fh:
            await fh.write(file_bytes)

        return path

    # ------------------------------------------------------------------ #
    #  Jadval tekshiruvi                                                   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def is_within_schedule(schedule_start: str, schedule_end: str) -> bool:
        """
        Hozirgi vaqt qo'ng'iroq jadvaliga to'g'ri keladimi?
        schedule_start / schedule_end — "HH:MM" formatida.
        """
        now = datetime.now().strftime("%H:%M")
        return schedule_start <= now <= schedule_end


asterisk_service = AsteriskService()

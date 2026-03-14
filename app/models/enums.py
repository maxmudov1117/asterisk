import enum


class CampaignStatus(str, enum.Enum):
    draft = "draft"
    active = "active"
    paused = "paused"
    completed = "completed"


class CallStatus(str, enum.Enum):
    pending = "pending"        # Kutmoqda
    calling = "calling"        # Qo'ng'iroq ketmoqda (.call fayl yaratilgan)
    answered = "answered"      # Javob berildi
    no_answer = "no_answer"    # Javob yo'q
    busy = "busy"              # Band
    failed = "failed"          # Xatolik
    blacklisted = "blacklisted"  # Qora ro'yxatda

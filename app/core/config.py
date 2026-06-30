from typing import List

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str

    # JWT
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # AGI service auth (Asterisk → FastAPI callback uchun)
    AGI_API_KEY: str = "change-me-agi-key"

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"

    # CORS — vergul bilan ajratilgan origin ro'yxati yoki "*"
    CORS_ORIGINS: str = "*"

    # Asterisk
    ASTERISK_SPOOL_DIR: str = "/var/spool/asterisk/outgoing"
    ASTERISK_SOUNDS_DIR: str = "/var/lib/asterisk/sounds/autocall"
    ASTERISK_SIP_TRUNK: str = "SIP/trunk"

    # Call defaults
    CALL_SCHEDULE_START: str = "09:00"
    CALL_SCHEDULE_END: str = "20:00"
    MAX_RETRIES: int = 3
    RETRY_TIME: int = 60
    WAIT_TIME: int = 30
    MAX_CONCURRENT_CALLS: int = 50

    # Scheduler — necha soniyada bir marta pending/retry calllarni tekshirish
    SCHEDULER_INTERVAL: int = 15

    # Admin
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin123"

    @property
    def cors_origins_list(self) -> List[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

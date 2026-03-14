from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str

    # JWT
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"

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

    # Admin
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin123"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

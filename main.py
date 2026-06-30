from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ────────────────────────────────────────────────────────
    from app.db.session import create_all_tables
    from app.services.scheduler import call_scheduler

    await create_all_tables()
    await _ensure_default_admin()
    await call_scheduler.start()
    print("✅ Server tayyor")
    yield
    # ── Shutdown ───────────────────────────────────────────────────────
    await call_scheduler.stop()
    print("Server yopildi")


async def _ensure_default_admin():
    """Birinchi marta ishga tushganda admin yaratish."""
    from app.db.session import AsyncSessionLocal
    from app.crud.user import user_crud
    from app.schemas.auth import UserCreate

    async with AsyncSessionLocal() as db:
        existing = await user_crud.get_by_username(db, settings.ADMIN_USERNAME)
        if not existing:
            await user_crud.create(
                db,
                UserCreate(
                    username=settings.ADMIN_USERNAME,
                    password=settings.ADMIN_PASSWORD,
                    is_admin=True,
                ),
            )
            print(f"✅ Admin yaratildi → username: {settings.ADMIN_USERNAME}")


app = FastAPI(
    title="AutoCall API",
    description=(
        "Asterisk + FastAPI asosida qurilgan avtomatik qo'ng'iroq tizimi.\n\n"
        "**Qo'ng'iroq jarayoni:**\n"
        "1. Kampaniya yaratish + audio yuklash\n"
        "2. Telefon raqamlar qo'shish (yoki CSV import)\n"
        "3. `POST /campaigns/{id}/start` → pending calllar uchun `.call` fayl yaratiladi\n"
        "4. Asterisk `.call` faylni o'qib qo'ng'iroq qiladi\n"
        "5. AGI script natijani `PATCH /calls/{id}/result` ga yuboradi\n"
    ),
    version="2.0.0",
    lifespan=lifespan,
)

_cors_origins = settings.cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    # "*" origin bilan credentials birga ishlamaydi (brauzer rad etadi).
    # Token Authorization header orqali yuboriladi, cookie kerak emas.
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", tags=["Health"])
async def root():
    return {"app": "AutoCall API", "version": "2.0.0", "docs": "/docs"}


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}


from fastapi.responses import FileResponse

@app.get("/panel")
async def panel():
    return FileResponse("autocall_panel.html")


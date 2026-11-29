from contextlib import asynccontextmanager
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import router as auth_router, seed_demo_users
from app.db import get_connection, init_db
from app.routers.complaints import router as complaints_router
from app.routers.nlp import router as nlp_router
from app.services.nlp import is_demo_mode

ROOT_ENV = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(ROOT_ENV, override=False)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_demo_users()
    yield


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


app = FastAPI(title="DropFix API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(nlp_router)
app.include_router(complaints_router)


@app.get("/health")
def health() -> dict:
    demo_mode = is_demo_mode()
    with get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
    return {
        "status": "ok",
        "database": "ok",
        "demo_mode": demo_mode,
        "complaints_count": int(count),
    }

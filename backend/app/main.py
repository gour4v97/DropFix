from contextlib import asynccontextmanager
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import get_connection, init_db

ROOT_ENV = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(ROOT_ENV, override=False)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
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


@app.get("/health")
def health() -> dict:
    demo_mode = (os.getenv("DEMO_MODE") or "true").strip().lower() in {"1", "true", "yes"}
    with get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
    return {
        "status": "ok",
        "database": "ok",
        "demo_mode": demo_mode,
        "complaints_count": int(count),
    }

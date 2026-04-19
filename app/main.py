from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(
    title="StatCore API",
    version="0.1.0",
    description="StatCore platform for realtime sports prediction, StatsBomb ingestion and live analytical serving.",
)
app.mount(
    "/assets",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="assets",
)
app.include_router(router)

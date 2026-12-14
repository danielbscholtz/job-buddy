from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.errors import register_error_handlers
from app.routers import board, health, jobs, notes, sources, sync, updates
from app.services import schedule


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler = schedule.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(jobs.router)
    app.include_router(notes.router)
    app.include_router(board.router)
    app.include_router(sources.router)
    app.include_router(sync.router)
    app.include_router(updates.router)
    return app


app = create_app()

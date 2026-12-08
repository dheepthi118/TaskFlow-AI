"""TaskFlow AI backend entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import ai, auth, calendar, emails, misc, notes, planner, tasks
from app.core.config import settings
from app.database.database import Base, engine
from app.seed import seed_if_empty

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("taskflow")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_if_empty()
    # APScheduler for reminders
    scheduler = None
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from app.services.reminder_service import deliver_due_reminders

        scheduler = BackgroundScheduler()
        scheduler.add_job(deliver_due_reminders, "interval",
                          seconds=settings.REMINDER_POLL_SECONDS, id="reminders")
        scheduler.start()
        logger.info("APScheduler started: reminders every %ss", settings.REMINDER_POLL_SECONDS)
    except Exception:
        logger.exception("Scheduler could not start; reminders will use lazy delivery")
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description="Autonomous Personal Productivity Agent API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(planner.router)
app.include_router(calendar.router)
app.include_router(ai.router)
app.include_router(emails.router)
app.include_router(notes.router)
app.include_router(misc.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": settings.VERSION,
            "llm_provider": settings.LLM_PROVIDER}


@app.get("/")
def root():
    return {"app": settings.APP_NAME, "docs": "/docs"}

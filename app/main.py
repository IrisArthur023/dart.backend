from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import Base, engine
from app.models import (  # noqa: F401 - register models with SQLAlchemy metadata
    AIConversation,
    AIMessage,
    Course,
    MCPConnection,
    OAuthAccount,
    Project,
    Reminder,
    StudySession,
    Task,
    User,
)
from app.routers import (
    ai,
    auth,
    courses,
    integrations,
    projects,
    reminders,
    study_sessions,
    tasks,
)
from app.services.reminder_scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    # In development/SQLite mode, ensure tables exist automatically;
    # production should run `alembic upgrade head`.
    if settings.normalized_database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    if settings.enable_scheduler:
        start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend API for Dart — featuring Google OAuth sign-in with automatic "
            "Google Calendar & Gmail integration, full MCP server directory & connection "
            "management, projects, tasks, courses, study sessions, reminders, and AI assistant."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_v1_prefix
    application.include_router(auth.router, prefix=prefix)
    application.include_router(projects.router, prefix=prefix)
    application.include_router(tasks.router, prefix=prefix)
    application.include_router(courses.router, prefix=prefix)
    application.include_router(study_sessions.router, prefix=prefix)
    application.include_router(reminders.router, prefix=prefix)
    application.include_router(ai.router, prefix=prefix)
    application.include_router(integrations.router, prefix=prefix)

    @application.get("/health", tags=["health"])
    def health_check():
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "google_oauth_configured": settings.google_oauth_configured,
            "ai_provider": settings.ai_provider,
        }

    return application


app = create_app()

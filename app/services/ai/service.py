"""High-level AI service combining user workspace context, MCP state, and persistence."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.ai import AIConversation, AIMessage
from app.models.course import Course
from app.models.integration import MCPConnection
from app.models.project import Project
from app.models.reminder import Reminder
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.schemas.ai import AIChatRequest, AIChatResponse, StudyPlanRequest, TaskBreakdownRequest
from app.services.ai.client import AICompletion, ai_client
from app.services.ai.prompts import (
    build_study_plan_prompt,
    build_task_breakdown_prompt,
    get_system_prompt,
)
from app.services.mcp_catalog import ASSISTANT_PROFILES_BY_KEY


def build_workspace_context(db: Session, user: User) -> tuple[str, list[str]]:
    projects = db.query(Project).filter(Project.user_id == user.id).limit(10).all()
    courses = db.query(Course).filter(Course.user_id == user.id).limit(10).all()
    open_tasks = (
        db.query(Task)
        .filter(Task.user_id == user.id, Task.status != TaskStatus.DONE)
        .limit(15)
        .all()
    )
    upcoming_reminders = (
        db.query(Reminder)
        .filter(Reminder.user_id == user.id, Reminder.is_dismissed.is_(False))
        .limit(10)
        .all()
    )
    enabled_mcps = (
        db.query(MCPConnection)
        .filter(MCPConnection.user_id == user.id, MCPConnection.enabled.is_(True))
        .all()
    )
    mcp_keys = [m.server_key for m in enabled_mcps]

    lines = [
        f"User: {user.full_name or user.email} (timezone: {user.timezone})",
        f"Active Projects ({len(projects)}): " + (", ".join(p.name for p in projects) or "none"),
        f"Courses ({len(courses)}): " + (", ".join(c.title for c in courses) or "none"),
        f"Open Tasks ({len(open_tasks)}): "
        + (", ".join(f"{t.title} [{t.priority.value}]" for t in open_tasks) or "none"),
        f"Upcoming Reminders ({len(upcoming_reminders)}): "
        + (", ".join(r.title for r in upcoming_reminders) or "none"),
        f"Enabled MCP Servers ({len(mcp_keys)}): " + (", ".join(mcp_keys) or "none"),
    ]
    return "\n".join(lines), mcp_keys


async def chat_with_assistant(
    db: Session, user: User, payload: AIChatRequest
) -> AIChatResponse:
    profile = payload.assistant_profile if payload.assistant_profile in ASSISTANT_PROFILES_BY_KEY else "personal"

    conversation: AIConversation | None = None
    if payload.conversation_id:
        conversation = (
            db.query(AIConversation)
            .filter(AIConversation.id == payload.conversation_id, AIConversation.user_id == user.id)
            .first()
        )
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found."
            )
    else:
        conversation = AIConversation(
            user_id=user.id,
            title=payload.message[:80].strip() or "New conversation",
            assistant_profile=profile,
        )
        db.add(conversation)
        db.flush()

    user_msg = AIMessage(
        conversation_id=conversation.id,
        role="user",
        content=payload.message,
    )
    db.add(user_msg)
    db.flush()

    history_rows = (
        db.query(AIMessage)
        .filter(AIMessage.conversation_id == conversation.id)
        .order_by(AIMessage.created_at.asc())
        .limit(20)
        .all()
    )
    messages = [{"role": row.role, "content": row.content} for row in history_rows]

    workspace_context = ""
    active_mcps: list[str] = []
    if payload.include_workspace_context:
        workspace_context, active_mcps = build_workspace_context(db, user)

    system_prompt = get_system_prompt(conversation.assistant_profile, workspace_context)
    completion = await ai_client.complete(system_prompt=system_prompt, messages=messages)

    assistant_msg = AIMessage(
        conversation_id=conversation.id,
        role="assistant",
        content=completion.content,
        provider=completion.provider,
        model=completion.model,
    )
    db.add(assistant_msg)
    db.commit()

    return AIChatResponse(
        conversation_id=conversation.id,
        assistant_profile=conversation.assistant_profile,
        reply=completion.content,
        provider=completion.provider,
        model=completion.model,
        active_mcp_servers=active_mcps,
    )


async def generate_study_plan(
    db: Session, user: User, payload: StudyPlanRequest
) -> AICompletion:
    course_q = db.query(Course).filter(Course.user_id == user.id)
    if payload.course_ids:
        course_q = course_q.filter(Course.id.in_(payload.course_ids))
    courses = course_q.all()

    tasks = (
        db.query(Task)
        .filter(Task.user_id == user.id, Task.status != TaskStatus.DONE)
        .all()
    )

    courses_summary = (
        "\n".join(
            f"- {c.code + ': ' if c.code else ''}{c.title}"
            + (f" (exam: {c.exam_date.isoformat()})" if c.exam_date else "")
            for c in courses
        )
        or "No courses added yet."
    )
    tasks_summary = (
        "\n".join(
            f"- {t.title} (priority: {t.priority.value}"
            + (f", due: {t.due_at.isoformat()}" if t.due_at else "")
            + ")"
            for t in tasks
        )
        or "No open tasks."
    )

    prompt = build_study_plan_prompt(
        courses_summary=courses_summary,
        tasks_summary=tasks_summary,
        days_ahead=payload.days_ahead,
        daily_hours=payload.daily_hours,
        goal=payload.goal,
    )
    system_prompt = get_system_prompt("personal")
    return await ai_client.complete(
        system_prompt=system_prompt,
        messages=[{"role": "user", "content": prompt}],
    )


async def generate_task_breakdown(payload: TaskBreakdownRequest) -> AICompletion:
    prompt = build_task_breakdown_prompt(
        title=payload.title,
        description=payload.description,
        max_subtasks=payload.max_subtasks,
    )
    system_prompt = get_system_prompt("project_manager")
    return await ai_client.complete(
        system_prompt=system_prompt,
        messages=[{"role": "user", "content": prompt}],
    )

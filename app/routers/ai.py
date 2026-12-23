from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.ai import AIConversation
from app.models.user import User
from app.schemas.ai import (
    AIChatRequest,
    AIChatResponse,
    AIConversationDetail,
    AIConversationRead,
    StudyPlanRequest,
    TaskBreakdownRequest,
)
from app.schemas.integration import AssistantProfileEntry
from app.services.ai.service import (
    chat_with_assistant,
    generate_study_plan,
    generate_task_breakdown,
)
from app.services.mcp_catalog import ASSISTANT_PROFILES

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/profiles", response_model=list[AssistantProfileEntry])
def list_assistant_profiles():
    """Return the 5 AI assistant profiles and their recommended MCP servers."""
    return ASSISTANT_PROFILES


@router.post("/chat", response_model=AIChatResponse)
async def ai_chat(
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await chat_with_assistant(db, current_user, payload)


@router.get("/conversations", response_model=list[AIConversationRead])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(AIConversation)
        .filter(AIConversation.user_id == current_user.id)
        .order_by(AIConversation.updated_at.desc())
        .all()
    )


@router.get("/conversations/{conversation_id}", response_model=AIConversationDetail)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == current_user.id)
        .first()
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found."
        )
    return conv


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == current_user.id)
        .first()
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found."
        )
    db.delete(conv)
    db.commit()


@router.post("/study-plan")
async def create_study_plan(
    payload: StudyPlanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    completion = await generate_study_plan(db, current_user, payload)
    return {
        "plan": completion.content,
        "provider": completion.provider,
        "model": completion.model,
    }


@router.post("/task-breakdown")
async def task_breakdown(
    payload: TaskBreakdownRequest,
    current_user: User = Depends(get_current_user),
):
    completion = await generate_task_breakdown(payload)
    return {
        "breakdown": completion.content,
        "provider": completion.provider,
        "model": completion.model,
    }

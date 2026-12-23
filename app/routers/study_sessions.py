from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.study_session import StudySession
from app.models.user import User
from app.schemas.study_session import (
    StudySessionCreate,
    StudySessionRead,
    StudySessionStats,
    StudySessionUpdate,
)

router = APIRouter(prefix="/study-sessions", tags=["study_sessions"])


@router.get("", response_model=list[StudySessionRead])
def list_study_sessions(
    course_id: str | None = Query(default=None),
    task_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(StudySession).filter(StudySession.user_id == current_user.id)
    if course_id:
        query = query.filter(StudySession.course_id == course_id)
    if task_id:
        query = query.filter(StudySession.task_id == task_id)
    return query.order_by(StudySession.started_at.desc()).all()


@router.get("/stats", response_model=StudySessionStats)
def study_session_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = db.query(StudySession).filter(StudySession.user_id == current_user.id).all()
    total_sessions = len(sessions)
    total_minutes = sum(
        s.actual_minutes if s.actual_minutes is not None else s.planned_minutes
        for s in sessions
    )
    ratings = [s.focus_rating for s in sessions if s.focus_rating is not None]
    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None
    return StudySessionStats(
        total_sessions=total_sessions,
        total_minutes=total_minutes,
        average_focus_rating=avg_rating,
    )


@router.post("", response_model=StudySessionRead, status_code=status.HTTP_201_CREATED)
def create_study_session(
    payload: StudySessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.model_dump()
    if data.get("started_at") is None:
        data["started_at"] = datetime.now(timezone.utc)
    session = StudySession(user_id=current_user.id, **data)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/{session_id}", response_model=StudySessionRead)
def get_study_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(StudySession)
        .filter(StudySession.id == session_id, StudySession.user_id == current_user.id)
        .first()
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study session not found."
        )
    return session


@router.patch("/{session_id}", response_model=StudySessionRead)
def update_study_session(
    session_id: str,
    payload: StudySessionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(StudySession)
        .filter(StudySession.id == session_id, StudySession.user_id == current_user.id)
        .first()
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study session not found."
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(session, field, value)
    db.commit()
    db.refresh(session)
    return session


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(StudySession)
        .filter(StudySession.id == session_id, StudySession.user_id == current_user.id)
        .first()
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study session not found."
        )
    db.delete(session)
    db.commit()

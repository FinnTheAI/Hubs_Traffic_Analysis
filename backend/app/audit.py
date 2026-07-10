from collections.abc import Generator
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Database
from app.models import AuditLog


def record_audit(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: int | None,
    timezone: str,
    detail: str | None = None,
) -> None:
    session.add(
        AuditLog(
            occurred_at=datetime.now(ZoneInfo(timezone)),
            actor="admin",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail[:500] if detail else None,
        )
    )


def create_audit_router(database: Database) -> APIRouter:
    router = APIRouter(prefix="/api/audit", tags=["audit"])

    def get_session() -> Generator[Session, None, None]:
        with database.session_factory() as session:
            yield session

    SessionDependency = Annotated[Session, Depends(get_session)]

    @router.get("")
    def list_audit(
        session: SessionDependency,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> list[dict]:
        entries = session.scalars(
            select(AuditLog).order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(limit)
        ).all()
        return [
            {
                "id": entry.id,
                "occurred_at": entry.occurred_at,
                "actor": entry.actor,
                "action": entry.action,
                "entity_type": entry.entity_type,
                "entity_id": entry.entity_id,
                "detail": entry.detail,
            }
            for entry in entries
        ]

    return router

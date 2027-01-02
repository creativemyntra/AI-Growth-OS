"""Domain service for Goals and Milestones (reusable by future MCP tools per PD-010)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import record_audit_event
from ..models import Goal, Milestone
from ..schemas.goals import GoalCreate, GoalUpdate, MilestoneCreate, MilestoneUpdate


GOAL_TRANSITIONS: dict[str, frozenset[str]] = {
    "active": frozenset({"paused", "completed", "archived"}),
    "paused": frozenset({"active", "archived"}),
    "completed": frozenset({"archived"}),
    "archived": frozenset(),
}

MILESTONE_TRANSITIONS: dict[str, frozenset[str]] = {
    "planned": frozenset({"in_progress", "blocked", "completed"}),
    "in_progress": frozenset({"planned", "blocked", "completed"}),
    "blocked": frozenset({"planned", "in_progress"}),
    "completed": frozenset(),
}


def list_goals(
    session: Session,
    *,
    learner_id: uuid.UUID,
    limit: int = 25,
) -> list[Goal]:
    bounded_limit = max(1, min(limit, 100))
    return list(
        session.scalars(
            select(Goal)
            .where(Goal.learner_id == learner_id)
            .order_by(Goal.created_at.desc(), Goal.id.desc())
            .limit(bounded_limit)
        ).all()
    )


def get_goal_for_learner(
    session: Session,
    *,
    learner_id: uuid.UUID,
    goal_id: uuid.UUID,
    correlation_id: str,
) -> Goal:
    goal = session.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.learner_id == learner_id)
    )
    if goal is None:
        exists_other = session.scalar(select(Goal.id).where(Goal.id == goal_id))
        if exists_other is not None:
            record_audit_event(
                session,
                actor_learner_id=learner_id,
                action="goal.cross_account_denied",
                resource_type="goal",
                resource_id=str(goal_id),
                outcome="not_found_masked",
                correlation_id=correlation_id,
            )
            session.commit()
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Goal not found."},
        )
    return goal


def create_goal(
    session: Session,
    *,
    learner_id: uuid.UUID,
    payload: GoalCreate,
    correlation_id: str,
) -> Goal:
    goal = Goal(
        learner_id=learner_id,
        title=payload.title,
        outcome_statement=payload.outcome_statement,
        target_date=payload.target_date,
        status="active",
    )
    session.add(goal)
    session.flush()
    record_audit_event(
        session,
        actor_learner_id=learner_id,
        action="goal.created",
        resource_type="goal",
        resource_id=str(goal.id),
        outcome="ok",
        correlation_id=correlation_id,
    )
    return goal


def update_goal(
    session: Session,
    *,
    learner_id: uuid.UUID,
    goal_id: uuid.UUID,
    payload: GoalUpdate,
    correlation_id: str,
) -> Goal:
    goal = get_goal_for_learner(
        session,
        learner_id=learner_id,
        goal_id=goal_id,
        correlation_id=correlation_id,
    )
    changed_fields: list[str] = []
    data = payload.model_dump(exclude_unset=True)

    if "status" in data and data["status"] is not None:
        target = str(data["status"])
        if target != goal.status:
            allowed = GOAL_TRANSITIONS.get(goal.status, frozenset())
            if target not in allowed:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "invalid_state_transition",
                        "message": f"Cannot transition goal from '{goal.status}' to '{target}'.",
                    },
                )
            from_status = goal.status
            goal.status = target
            changed_fields.append("status")
            record_audit_event(
                session,
                actor_learner_id=learner_id,
                action="goal.status_changed",
                resource_type="goal",
                resource_id=str(goal.id),
                outcome="ok",
                correlation_id=correlation_id,
                metadata={"from_status": from_status, "to_status": target},
            )

    for field in ("title", "outcome_statement", "target_date"):
        if field in data:
            setattr(goal, field, data[field])
            changed_fields.append(field)

    if changed_fields and changed_fields != ["status"]:
        record_audit_event(
            session,
            actor_learner_id=learner_id,
            action="goal.updated",
            resource_type="goal",
            resource_id=str(goal.id),
            outcome="ok",
            correlation_id=correlation_id,
            metadata={"fields": sorted(changed_fields)},
        )

    session.commit()
    session.refresh(goal)
    return goal


def list_milestones(
    session: Session,
    *,
    learner_id: uuid.UUID,
    goal_id: uuid.UUID,
    correlation_id: str,
    limit: int = 25,
) -> list[Milestone]:
    get_goal_for_learner(
        session,
        learner_id=learner_id,
        goal_id=goal_id,
        correlation_id=correlation_id,
    )
    bounded_limit = max(1, min(limit, 100))
    return list(
        session.scalars(
            select(Milestone)
            .where(Milestone.learner_id == learner_id, Milestone.goal_id == goal_id)
            .order_by(Milestone.due_date.asc(), Milestone.id.asc())
            .limit(bounded_limit)
        ).all()
    )


def create_milestone(
    session: Session,
    *,
    learner_id: uuid.UUID,
    goal_id: uuid.UUID,
    payload: MilestoneCreate,
    correlation_id: str,
) -> Milestone:
    get_goal_for_learner(
        session,
        learner_id=learner_id,
        goal_id=goal_id,
        correlation_id=correlation_id,
    )
    milestone = Milestone(
        learner_id=learner_id,
        goal_id=goal_id,
        title=payload.title,
        due_date=payload.due_date,
        status="planned",
    )
    session.add(milestone)
    session.flush()
    record_audit_event(
        session,
        actor_learner_id=learner_id,
        action="milestone.created",
        resource_type="milestone",
        resource_id=str(milestone.id),
        outcome="ok",
        correlation_id=correlation_id,
    )
    return milestone


def update_milestone(
    session: Session,
    *,
    learner_id: uuid.UUID,
    milestone_id: uuid.UUID,
    payload: MilestoneUpdate,
    correlation_id: str,
) -> Milestone:
    milestone = session.scalar(
        select(Milestone).where(
            Milestone.id == milestone_id,
            Milestone.learner_id == learner_id,
        )
    )
    if milestone is None:
        exists_other = session.scalar(select(Milestone.id).where(Milestone.id == milestone_id))
        if exists_other is not None:
            record_audit_event(
                session,
                actor_learner_id=learner_id,
                action="milestone.cross_account_denied",
                resource_type="milestone",
                resource_id=str(milestone_id),
                outcome="not_found_masked",
                correlation_id=correlation_id,
            )
            session.commit()
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Milestone not found."},
        )

    data = payload.model_dump(exclude_unset=True)
    changed_fields: list[str] = []

    if "status" in data and data["status"] is not None:
        target = str(data["status"])
        if target != milestone.status:
            allowed = MILESTONE_TRANSITIONS.get(milestone.status, frozenset())
            if target not in allowed:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "invalid_state_transition",
                        "message": f"Cannot transition milestone from '{milestone.status}' to '{target}'.",
                    },
                )
            from_status = milestone.status
            milestone.status = target
            if target == "completed":
                milestone.completed_at = datetime.now(timezone.utc)
            changed_fields.append("status")
            record_audit_event(
                session,
                actor_learner_id=learner_id,
                action="milestone.status_changed",
                resource_type="milestone",
                resource_id=str(milestone.id),
                outcome="ok",
                correlation_id=correlation_id,
                metadata={"from_status": from_status, "to_status": target},
            )

    for field in ("title", "due_date"):
        if field in data:
            setattr(milestone, field, data[field])
            changed_fields.append(field)

    if changed_fields and changed_fields != ["status"]:
        record_audit_event(
            session,
            actor_learner_id=learner_id,
            action="milestone.updated",
            resource_type="milestone",
            resource_id=str(milestone.id),
            outcome="ok",
            correlation_id=correlation_id,
            metadata={"fields": sorted(changed_fields)},
        )

    session.commit()
    session.refresh(milestone)
    return milestone

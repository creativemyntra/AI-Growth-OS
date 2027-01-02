"""FastAPI router for Goals and Milestones (/api/v1)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..deps import get_db_session, require_verified_learner
from ..errors import _resolve_request_id
from ..idempotency import (
    IDEMPOTENCY_HEADER,
    REPLAY_HEADER,
    hash_request_payload,
    lookup_idempotent_response,
    store_idempotent_response,
    validate_idempotency_key,
)
from ..models import Learner
from ..schemas.goals import (
    GoalCreate,
    GoalOut,
    GoalUpdate,
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    PaginatedGoals,
    PaginatedMilestones,
)
from ..services import goals as goals_service


router = APIRouter(tags=["goals"])


@router.get("/goals", response_model=PaginatedGoals)
def list_goals_endpoint(
    limit: int = Query(default=25, ge=1, le=100),
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> PaginatedGoals:
    items = goals_service.list_goals(session, learner_id=learner.id, limit=limit)
    return PaginatedGoals(items=[GoalOut.model_validate(item) for item in items])


@router.post("/goals", response_model=GoalOut, status_code=201)
def create_goal_endpoint(
    payload: GoalCreate,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias=IDEMPOTENCY_HEADER),
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> GoalOut | JSONResponse:
    request_id = _resolve_request_id(request)
    key = validate_idempotency_key(idempotency_key)
    request_hash = hash_request_payload(payload.model_dump(mode="json"))
    endpoint_key = "POST:/api/v1/goals"

    if key is not None:
        replayed = lookup_idempotent_response(
            session,
            learner_id=learner.id,
            endpoint_key=endpoint_key,
            idempotency_key=key,
            request_hash=request_hash,
        )
        if replayed is not None:
            status_code, body = replayed
            return JSONResponse(
                status_code=status_code,
                content=body,
                headers={REPLAY_HEADER: "true"},
            )

    goal = goals_service.create_goal(
        session,
        learner_id=learner.id,
        payload=payload,
        correlation_id=request_id,
    )
    out = GoalOut.model_validate(goal)
    if key is not None:
        store_idempotent_response(
            session,
            learner_id=learner.id,
            endpoint_key=endpoint_key,
            idempotency_key=key,
            request_hash=request_hash,
            response_status=201,
            response_body=out.model_dump(mode="json"),
        )
    session.commit()
    response.status_code = 201
    return out


@router.get("/goals/{goal_id}", response_model=GoalOut)
def get_goal_endpoint(
    goal_id: uuid.UUID,
    request: Request,
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> GoalOut:
    goal = goals_service.get_goal_for_learner(
        session,
        learner_id=learner.id,
        goal_id=goal_id,
        correlation_id=_resolve_request_id(request),
    )
    return GoalOut.model_validate(goal)


@router.patch("/goals/{goal_id}", response_model=GoalOut)
def update_goal_endpoint(
    goal_id: uuid.UUID,
    payload: GoalUpdate,
    request: Request,
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> GoalOut:
    goal = goals_service.update_goal(
        session,
        learner_id=learner.id,
        goal_id=goal_id,
        payload=payload,
        correlation_id=_resolve_request_id(request),
    )
    return GoalOut.model_validate(goal)


@router.get("/goals/{goal_id}/milestones", response_model=PaginatedMilestones)
def list_milestones_endpoint(
    goal_id: uuid.UUID,
    request: Request,
    limit: int = Query(default=25, ge=1, le=100),
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> PaginatedMilestones:
    items = goals_service.list_milestones(
        session,
        learner_id=learner.id,
        goal_id=goal_id,
        correlation_id=_resolve_request_id(request),
        limit=limit,
    )
    return PaginatedMilestones(items=[MilestoneOut.model_validate(item) for item in items])


@router.post("/goals/{goal_id}/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone_endpoint(
    goal_id: uuid.UUID,
    payload: MilestoneCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias=IDEMPOTENCY_HEADER),
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> MilestoneOut | JSONResponse:
    request_id = _resolve_request_id(request)
    key = validate_idempotency_key(idempotency_key)
    request_hash = hash_request_payload(payload.model_dump(mode="json"))
    endpoint_key = f"POST:/api/v1/goals/{goal_id}/milestones"

    if key is not None:
        replayed = lookup_idempotent_response(
            session,
            learner_id=learner.id,
            endpoint_key=endpoint_key,
            idempotency_key=key,
            request_hash=request_hash,
        )
        if replayed is not None:
            status_code, body = replayed
            return JSONResponse(
                status_code=status_code,
                content=body,
                headers={REPLAY_HEADER: "true"},
            )

    milestone = goals_service.create_milestone(
        session,
        learner_id=learner.id,
        goal_id=goal_id,
        payload=payload,
        correlation_id=request_id,
    )
    out = MilestoneOut.model_validate(milestone)
    if key is not None:
        store_idempotent_response(
            session,
            learner_id=learner.id,
            endpoint_key=endpoint_key,
            idempotency_key=key,
            request_hash=request_hash,
            response_status=201,
            response_body=out.model_dump(mode="json"),
        )
    session.commit()
    return out


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone_endpoint(
    milestone_id: uuid.UUID,
    payload: MilestoneUpdate,
    request: Request,
    learner: Learner = Depends(require_verified_learner),
    session: Session = Depends(get_db_session),
) -> MilestoneOut:
    milestone = goals_service.update_milestone(
        session,
        learner_id=learner.id,
        milestone_id=milestone_id,
        payload=payload,
        correlation_id=_resolve_request_id(request),
    )
    return MilestoneOut.model_validate(milestone)

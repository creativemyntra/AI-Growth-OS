"""Strict Pydantic v2 schemas for Goals and Milestones (extra='forbid')."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


GoalStatus = Literal["active", "paused", "completed", "archived"]
MilestoneStatus = Literal["planned", "in_progress", "completed", "blocked"]


class GoalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    outcome_statement: str = Field(default="", max_length=2000)
    target_date: date | None = None


class GoalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=200)
    outcome_statement: str | None = Field(default=None, max_length=2000)
    target_date: date | None = None
    status: GoalStatus | None = None

    @field_validator("title", "outcome_statement", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null.")
        return value


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    outcome_statement: str
    target_date: date | None
    status: GoalStatus
    created_at: datetime
    updated_at: datetime


class PaginatedGoals(BaseModel):
    items: list[GoalOut]
    next_cursor: str | None = None


class MilestoneCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    due_date: date | None = None


class MilestoneUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_date: date | None = None
    status: MilestoneStatus | None = None

    @field_validator("title", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null.")
        return value


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    goal_id: uuid.UUID
    title: str
    due_date: date | None
    status: MilestoneStatus
    completed_at: datetime | None


class PaginatedMilestones(BaseModel):
    items: list[MilestoneOut]
    next_cursor: str | None = None

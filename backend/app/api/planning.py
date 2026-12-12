from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import PlanStage, PlanTask, Project

router = APIRouter()
StageStatus = Literal["not_started", "in_progress", "completed"]
TaskStatus = Literal["todo", "in_progress", "done"]
PlanTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


class StageCreate(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]


class StageUpdate(BaseModel):
    title: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] = None
    status: StageStatus | None = None


class TaskCreate(BaseModel):
    title: PlanTitle
    stage_id: UUID | None = None


class TaskUpdate(BaseModel):
    title: PlanTitle | None = None
    status: TaskStatus | None = None
    stage_id: UUID | None = None


class StageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    status: StageStatus
    progress: int = Field(ge=0, le=100)
    owner: str
    created_at: datetime


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    stage_id: UUID | None
    title: str
    status: TaskStatus
    progress: int = Field(ge=0, le=100)
    owner: str
    created_at: datetime


class PlanRead(BaseModel):
    stages: list[StageRead]
    tasks: list[TaskRead]


async def _project_exists(session: AsyncSession, project_id: UUID) -> None:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")


async def _get_stage(
    session: AsyncSession, project_id: UUID, stage_id: UUID
) -> PlanStage:
    stage = await session.scalar(
        select(PlanStage).where(
            PlanStage.id == stage_id, PlanStage.project_id == project_id
        )
    )
    if stage is None:
        raise HTTPException(status_code=404, detail="Plan stage not found.")
    return stage


async def _get_task(
    session: AsyncSession, project_id: UUID, task_id: UUID
) -> PlanTask:
    task = await session.scalar(
        select(PlanTask).where(
            PlanTask.id == task_id, PlanTask.project_id == project_id
        )
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Plan task not found.")
    return task


async def _recalculate_stage_progress(
    session: AsyncSession, stage_id: UUID | None
) -> None:
    if stage_id is None:
        return
    stage = await session.get(PlanStage, stage_id)
    if stage is None:
        return
    tasks = list(
        await session.scalars(select(PlanTask).where(PlanTask.stage_id == stage_id))
    )
    if stage.status == "completed":
        stage.progress = 100
    elif tasks:
        stage.progress = round(
            sum(task.progress for task in tasks) / len(tasks)
        )
    else:
        stage.progress = 0


@router.get("/projects/{project_id}/plan", response_model=PlanRead)
async def get_plan(
    project_id: UUID, session: AsyncSession = Depends(get_session)
) -> PlanRead:
    await _project_exists(session, project_id)
    stages = list(
        await session.scalars(
            select(PlanStage)
            .where(PlanStage.project_id == project_id)
            .order_by(PlanStage.created_at, PlanStage.id)
        )
    )
    tasks = list(
        await session.scalars(
            select(PlanTask)
            .where(PlanTask.project_id == project_id)
            .order_by(PlanTask.created_at, PlanTask.id)
        )
    )
    return PlanRead(stages=stages, tasks=tasks)


@router.post(
    "/projects/{project_id}/plan/stages",
    response_model=StageRead,
    status_code=201,
)
async def create_stage(
    project_id: UUID,
    request: StageCreate,
    session: AsyncSession = Depends(get_session),
) -> PlanStage:
    await _project_exists(session, project_id)
    stage = PlanStage(
        id=uuid4(), project_id=project_id, title=request.title, owner="You"
    )
    session.add(stage)
    await session.commit()
    await session.refresh(stage)
    return stage


@router.put(
    "/projects/{project_id}/plan/stages/{stage_id}", response_model=StageRead
)
async def update_stage(
    project_id: UUID,
    stage_id: UUID,
    request: StageUpdate,
    session: AsyncSession = Depends(get_session),
) -> PlanStage:
    await _project_exists(session, project_id)
    stage = await _get_stage(session, project_id, stage_id)
    updates = request.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(stage, field, value)
    await _recalculate_stage_progress(session, stage.id)
    await session.commit()
    await session.refresh(stage)
    return stage


@router.delete(
    "/projects/{project_id}/plan/stages/{stage_id}", status_code=204
)
async def delete_stage(
    project_id: UUID,
    stage_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    await _project_exists(session, project_id)
    stage = await _get_stage(session, project_id, stage_id)
    tasks = list(
        await session.scalars(select(PlanTask).where(PlanTask.stage_id == stage_id))
    )
    for task in tasks:
        task.stage_id = None
    await session.delete(stage)
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/projects/{project_id}/plan/tasks", response_model=TaskRead, status_code=201
)
async def create_task(
    project_id: UUID,
    request: TaskCreate,
    session: AsyncSession = Depends(get_session),
) -> PlanTask:
    await _project_exists(session, project_id)
    if request.stage_id is not None:
        await _get_stage(session, project_id, request.stage_id)
    task = PlanTask(
        id=uuid4(),
        project_id=project_id,
        stage_id=request.stage_id,
        title=request.title,
        owner="You",
    )
    session.add(task)
    await session.flush()
    await _recalculate_stage_progress(session, task.stage_id)
    await session.commit()
    await session.refresh(task)
    return task


@router.put(
    "/projects/{project_id}/plan/tasks/{task_id}", response_model=TaskRead
)
async def update_task(
    project_id: UUID,
    task_id: UUID,
    request: TaskUpdate,
    session: AsyncSession = Depends(get_session),
) -> PlanTask:
    await _project_exists(session, project_id)
    task = await _get_task(session, project_id, task_id)
    old_stage_id = task.stage_id
    updates = request.model_dump(exclude_unset=True)
    if "stage_id" in updates and updates["stage_id"] is not None:
        await _get_stage(session, project_id, updates["stage_id"])
    for field, value in updates.items():
        setattr(task, field, value)
    if "status" in updates:
        task.progress = 100 if task.status == "done" else 0
    await _recalculate_stage_progress(session, old_stage_id)
    await _recalculate_stage_progress(session, task.stage_id)
    await session.commit()
    await session.refresh(task)
    return task


@router.delete(
    "/projects/{project_id}/plan/tasks/{task_id}", status_code=204
)
async def delete_task(
    project_id: UUID,
    task_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    await _project_exists(session, project_id)
    task = await _get_task(session, project_id, task_id)
    stage_id = task.stage_id
    await session.delete(task)
    await session.flush()
    await _recalculate_stage_progress(session, stage_id)
    await session.commit()
    return Response(status_code=204)

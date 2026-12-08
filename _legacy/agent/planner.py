"""Structured daily-plan generation."""

from collections.abc import Callable
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .llm_service import (
    generate_response,
    load_system_prompt,
    parse_structured_response,
)
from .prioritizer import TaskForPriority, prioritize_tasks

Priority = Literal["low", "medium", "high", "urgent"]


class DailyPlanRequest(BaseModel):
    """Inputs required to generate a date- and timezone-aware plan."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    plan_date: date = Field(alias="date")
    timezone: str = Field(min_length=1)
    goals: list[str] = Field(default_factory=list)
    existing_tasks: list[TaskForPriority] = Field(
        default_factory=list, alias="existingTasks"
    )

    @model_validator(mode="after")
    def validate_timezone(self) -> "DailyPlanRequest":
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {self.timezone}") from exc
        return self


class ProposedPlanTask(TaskForPriority):
    """Candidate work returned by the LLM before priority ranking."""

    proposal_id: str = Field(alias="proposalId", pattern=r"^plan-[1-9][0-9]*$")
    priority: Priority | None = None
    description: str = Field(min_length=1, max_length=2000)
    reason: str = Field(min_length=1)


class PlanGeneration(BaseModel):
    """Validated LLM response before plan assembly."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=1000)
    tasks: list[ProposedPlanTask] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def validate_proposal_ids(self) -> "PlanGeneration":
        proposal_ids = [task.proposal_id for task in self.tasks]
        if len(set(proposal_ids)) != len(proposal_ids):
            raise ValueError("Every proposed plan task must have a unique proposalId.")

        by_id = {task.proposal_id: task for task in self.tasks}
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(proposal_id: str) -> None:
            if proposal_id in visiting:
                raise ValueError("Plan task dependencies cannot contain a cycle.")
            if proposal_id in visited:
                return
            visiting.add(proposal_id)
            for dependency in by_id[proposal_id].depends_on:
                if dependency in by_id:
                    visit(dependency)
            visiting.remove(proposal_id)
            visited.add(proposal_id)

        for proposal_id in by_id:
            visit(proposal_id)
        return self


class DailyPlanItem(BaseModel):
    """One ranked task or recommendation in a generated plan."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    task_id: str | None = Field(default=None, alias="taskId")
    proposal_id: str = Field(alias="proposalId")
    title: str
    description: str | None = None
    priority: Priority
    due_at: datetime | None = Field(default=None, alias="dueAt")
    rank: int = Field(ge=1)
    reason: str
    depends_on: list[str] = Field(default_factory=list, alias="dependsOn")


class DailyPlanResponse(BaseModel):
    """Daily plan response, using the API's camelCase JSON convention."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    date: date
    timezone: str
    summary: str
    items: list[DailyPlanItem]


def generate_daily_plan(
    request: DailyPlanRequest,
    *,
    llm_call: Callable[..., str] | None = None,
) -> DailyPlanResponse:
    """Generate and rank a proposed plan; this function does not persist tasks."""
    if not isinstance(request, DailyPlanRequest):
        request = DailyPlanRequest.model_validate(request)

    prompt = (
        "Create a practical daily plan for the requested date. Return exactly one "
        "JSON object with summary and tasks. Each task must include proposalId "
        "(unique plan-1, plan-2, ...), title, description, priority "
        "(low|medium|high|urgent or null when no priority was explicitly supplied), "
        "urgency "
        "(low|medium|high|critical or null), importance (low|medium|high or null), "
        "dueAt (ISO 8601 with timezone or null), reason, taskId (an existing task "
        "ID from the supplied list or null), and dependsOn (array of proposalId "
        "values or existing task IDs). Do not invent deadlines, existing IDs, "
        "urgency, or importance. Keep provided task deadlines and IDs unchanged. "
        "A plan is a proposal only; do not claim tasks were created or changed.\n"
        f"Plan request: {request.model_dump_json(by_alias=True, exclude_none=True)}"
    )
    response_text = (llm_call or generate_response)(
        prompt, system_prompt=load_system_prompt()
    )
    generated = parse_structured_response(response_text, PlanGeneration)

    existing_by_id = {
        task.task_id: task
        for task in request.existing_tasks
        if task.task_id is not None
    }
    known_task_ids = set(existing_by_id)
    proposal_ids = {task.proposal_id for task in generated.tasks}
    normalized_tasks = []
    for task in generated.tasks:
        if task.task_id is not None and task.task_id not in known_task_ids:
            raise ValueError("A plan item references an unknown existing task ID.")
        if task.task_id is not None:
            existing = existing_by_id[task.task_id]
            if task.title != existing.title:
                raise ValueError("A plan item changed an existing task title.")
            if (
                existing.description is not None
                and task.description != existing.description
            ):
                raise ValueError("A plan item changed an existing task description.")
            if existing.priority is not None and task.priority != existing.priority:
                raise ValueError("A plan item changed an existing task priority.")
            if existing.due_at is not None and task.due_at != existing.due_at:
                raise ValueError("A plan item changed an existing task deadline.")
            if existing.due_at is None and task.due_at is not None:
                raise ValueError("A plan item invented an existing task deadline.")
            if task.urgency != existing.urgency or task.importance != existing.importance:
                raise ValueError(
                    "A plan item invented or changed an existing task signal."
                )
            generated_task = task.model_copy(
                update={
                    "priority": existing.priority or task.priority,
                    "due_at": existing.due_at,
                    "depends_on": existing.depends_on,
                }
            )
        else:
            generated_task = task
        normalized_tasks.append(generated_task)
        if any(
            dependency not in known_task_ids | proposal_ids
            for dependency in generated_task.depends_on
        ):
            raise ValueError("A plan item references an unknown dependency.")
        if task.proposal_id in generated_task.depends_on:
            raise ValueError("A proposed plan task cannot depend on itself.")

    tasks_by_proposal_id = {task.proposal_id: task for task in normalized_tasks}
    priorities = prioritize_tasks(
        [
            TaskForPriority(
                taskId=task.proposal_id,
                title=task.title,
                description=task.description,
                priority=(
                    existing_by_id[task.task_id].priority
                    if task.task_id is not None
                    else None
                ),
                urgency=task.urgency,
                importance=task.importance,
                dueAt=task.due_at,
                dependsOn=task.depends_on,
            )
            for task in generated.tasks
        ]
    )
    priority_by_id = {task.task_id: task for task in priorities}
    remaining = set(tasks_by_proposal_id)
    ordered_proposal_ids: list[str] = []
    while remaining:
        ready = [
            ranked.task_id
            for ranked in priorities
            if ranked.task_id in remaining
            and not (
                set(tasks_by_proposal_id[ranked.task_id].depends_on) & remaining
            )
        ]
        if not ready:
            raise ValueError("Plan task dependencies cannot contain a cycle.")
        selected_id = ready[0]
        ordered_proposal_ids.append(selected_id)
        remaining.remove(selected_id)

    items = [
        DailyPlanItem(
            taskId=tasks_by_proposal_id[proposal_id].task_id,
            proposalId=proposal_id,
            title=tasks_by_proposal_id[proposal_id].title,
            description=tasks_by_proposal_id[proposal_id].description,
            priority=priority_by_id[proposal_id].priority,
            dueAt=tasks_by_proposal_id[proposal_id].due_at,
            rank=rank,
            reason=(
                f"{tasks_by_proposal_id[proposal_id].reason} "
                f"{priority_by_id[proposal_id].priority_reason}"
            ),
            dependsOn=tasks_by_proposal_id[proposal_id].depends_on,
        )
        for rank, proposal_id in enumerate(ordered_proposal_ids, start=1)
    ]
    return DailyPlanResponse(
        date=request.plan_date,
        timezone=request.timezone,
        summary=generated.summary,
        items=items,
    )

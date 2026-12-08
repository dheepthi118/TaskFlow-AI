"""Validated task decomposition without persistence or side effects."""

from collections.abc import Callable
from datetime import datetime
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


class TaskDecompositionRequest(BaseModel):
    """Goal and optional deadline supplied for decomposition."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    goal: str = Field(min_length=1)
    due_at: datetime | None = Field(default=None, alias="dueAt")
    timezone: str | None = None
    context: str | None = None

    @model_validator(mode="after")
    def require_aware_deadline(self) -> "TaskDecompositionRequest":
        if self.due_at is not None and self.due_at.tzinfo is None:
            raise ValueError("dueAt must include a timezone.")
        if self.timezone is not None:
            try:
                ZoneInfo(self.timezone)
            except ZoneInfoNotFoundError as exc:
                raise ValueError(f"Unknown timezone: {self.timezone}") from exc
        return self


class Subtask(BaseModel):
    """A proposed subtask with explicit dependency references."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    task_id: str = Field(alias="taskId", pattern=r"^step-[1-9][0-9]*$")
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    priority: Priority | None = None
    urgency: Literal["low", "medium", "high", "critical"] | None = None
    importance: Literal["low", "medium", "high"] | None = None
    due_at: datetime | None = Field(default=None, alias="dueAt")
    depends_on: list[str] = Field(default_factory=list, alias="dependsOn")

    @model_validator(mode="after")
    def require_aware_deadline(self) -> "Subtask":
        if self.due_at is not None and self.due_at.tzinfo is None:
            raise ValueError("Subtask dueAt values must include a timezone.")
        return self


class TaskDecomposition(BaseModel):
    """A dependency-checked set of proposed subtasks."""

    model_config = ConfigDict(extra="forbid")

    subtasks: list[Subtask] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def validate_dependencies(self) -> "TaskDecomposition":
        by_id = {task.task_id: task for task in self.subtasks}
        if len(by_id) != len(self.subtasks):
            raise ValueError("Subtask taskId values must be unique.")

        for task in self.subtasks:
            if task.task_id in task.depends_on:
                raise ValueError("A subtask cannot depend on itself.")
            if len(set(task.depends_on)) != len(task.depends_on):
                raise ValueError("Subtask dependencies must be unique.")
            if any(dependency not in by_id for dependency in task.depends_on):
                raise ValueError("Every dependency must reference a returned subtask.")

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(task_id: str) -> None:
            if task_id in visiting:
                raise ValueError("Subtask dependencies cannot contain a cycle.")
            if task_id in visited:
                return
            visiting.add(task_id)
            for dependency in by_id[task_id].depends_on:
                visit(dependency)
            visiting.remove(task_id)
            visited.add(task_id)

        for task_id in by_id:
            visit(task_id)
        return self


def decompose_task(
    request: TaskDecompositionRequest,
    *,
    llm_call: Callable[..., str] | None = None,
) -> TaskDecomposition:
    """Ask the local model for actionable, dependency-aware subtasks."""
    if not isinstance(request, TaskDecompositionRequest):
        request = TaskDecompositionRequest.model_validate(request)

    prompt = (
        "Break the user's goal into the smallest useful set of ordered, actionable "
        "subtasks. Return JSON with one field, subtasks: an array of objects with "
        "taskId (step-1, step-2, ...), title, description, priority "
        "(low|medium|high|urgent or null), urgency (low|medium|high|critical or "
        "null), importance (low|medium|high or null), "
        "dueAt (ISO 8601 with timezone or null), and "
        "dependsOn (array of taskId values). Include only genuine dependencies; "
        "do not create cycles or reference unknown subtasks. Do not invent dates; "
        "only assign a dueAt when it is supported by the request. Keep the parent "
        "deadline as an upper bound.\n"
        f"Request: {request.model_dump_json(by_alias=True, exclude_none=True)}"
    )
    response = (llm_call or generate_response)(
        prompt, system_prompt=load_system_prompt()
    )
    decomposition = parse_structured_response(response, TaskDecomposition)

    if request.due_at is not None and any(
        subtask.due_at is not None and subtask.due_at > request.due_at
        for subtask in decomposition.subtasks
    ):
        raise ValueError("A subtask deadline cannot be later than the parent deadline.")
    ranked = prioritize_tasks(
        [
            TaskForPriority(
                taskId=subtask.task_id,
                title=subtask.title,
                description=subtask.description,
                urgency=subtask.urgency,
                importance=subtask.importance,
                dueAt=subtask.due_at,
                dependsOn=subtask.depends_on,
            )
            for subtask in decomposition.subtasks
        ]
    )
    priority_by_id = {task.task_id: task.priority for task in ranked}
    ranked_ids = [task.task_id for task in ranked]
    by_id = {task.task_id: task for task in decomposition.subtasks}
    remaining = set(by_id)
    ordered_ids: list[str] = []
    while remaining:
        ready = [
            task_id
            for task_id in ranked_ids
            if task_id in remaining
            and not (set(by_id[task_id].depends_on) & remaining)
        ]
        if not ready:
            raise ValueError("Subtask dependencies cannot contain a cycle.")
        selected_id = ready[0]
        ordered_ids.append(selected_id)
        remaining.remove(selected_id)
    return TaskDecomposition(
        subtasks=[
            by_id[task_id].model_copy(update={"priority": priority_by_id[task_id]})
            for task_id in ordered_ids
        ]
    )

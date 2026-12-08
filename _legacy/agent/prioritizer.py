"""Explainable task ranking using explicit urgency, importance, and deadlines."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Priority = Literal["low", "medium", "high", "urgent"]
Urgency = Literal["low", "medium", "high", "critical"]
Importance = Literal["low", "medium", "high"]


class TaskForPriority(BaseModel):
    """Task signals used for ranking; absent signals are not inferred."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    task_id: str | None = Field(default=None, alias="taskId")
    title: str = Field(min_length=1)
    description: str | None = None
    priority: Priority | None = None
    urgency: Urgency | None = None
    importance: Importance | None = None
    due_at: datetime | None = Field(default=None, alias="dueAt")
    depends_on: list[str] = Field(default_factory=list, alias="dependsOn")

    @model_validator(mode="after")
    def require_aware_deadline(self) -> "TaskForPriority":
        if self.due_at is not None and self.due_at.tzinfo is None:
            raise ValueError("dueAt must include a timezone.")
        return self


class PrioritizedTask(TaskForPriority):
    """Ranked task with the priority decision and human-readable rationale."""

    priority: Priority
    rank: int = Field(ge=1)
    priority_reason: str = Field(alias="priorityReason")


def _deadline_bucket(due_at: datetime | None, now: datetime) -> int:
    if due_at is None:
        return 0
    hours_remaining = (due_at.astimezone(timezone.utc) - now).total_seconds() / 3600
    if hours_remaining < 0:
        return 5
    if hours_remaining <= 24:
        return 4
    if hours_remaining <= 72:
        return 3
    if hours_remaining <= 168:
        return 2
    return 1


def _urgency_rank(task: TaskForPriority) -> int:
    urgency_rank = {"low": 1, "medium": 2, "high": 3, "critical": 4}
    priority_rank = {"low": 1, "medium": 2, "high": 3, "urgent": 4}
    if task.urgency is not None:
        return urgency_rank[task.urgency]
    if task.priority is not None:
        return priority_rank[task.priority]
    return 0


def _derive_priority(
    task: TaskForPriority, deadline_bucket: int
) -> tuple[Priority, str]:
    if task.urgency == "critical" or deadline_bucket == 5:
        return "urgent", "Critical urgency or an overdue deadline requires attention first."
    if task.priority == "urgent":
        return "urgent", "Kept the explicitly supplied urgent priority."
    if (
        task.urgency == "high"
        or deadline_bucket == 4
        or task.importance == "high"
        or task.priority == "high"
    ):
        reasons = []
        if task.urgency == "high":
            reasons.append("high stated urgency")
        if deadline_bucket == 4:
            reasons.append("deadline within 24 hours")
        if task.importance == "high":
            reasons.append("high stated importance")
        if task.priority == "high":
            reasons.append("explicit high priority")
        return "high", "High priority because of " + ", ".join(reasons) + "."
    if (
        task.urgency == "medium"
        or task.importance == "medium"
        or deadline_bucket in {2, 3}
        or task.priority == "medium"
    ):
        reasons = []
        if task.urgency == "medium":
            reasons.append("medium stated urgency")
        if task.importance == "medium":
            reasons.append("medium stated importance")
        if deadline_bucket in {2, 3}:
            reasons.append("deadline within seven days")
        if task.priority == "medium":
            reasons.append("explicit medium priority")
        return "medium", "Medium priority because of " + ", ".join(reasons) + "."
    if (
        task.urgency == "low"
        or task.importance == "low"
        or deadline_bucket == 1
        or task.priority == "low"
    ):
        return "low", "Low priority based on the stated signal or later deadline."
    return (
        "medium",
        "No urgency, importance, or deadline signal was supplied; using neutral medium priority.",
    )


def prioritize_tasks(
    tasks: list[TaskForPriority | dict[str, object]],
    *,
    now: datetime | None = None,
) -> list[PrioritizedTask]:
    """Rank tasks deterministically; equal signals retain their input order.

    Deadline buckets are overdue, within 24 hours, within 72 hours, within
    seven days, later, and no deadline. The current time can be supplied for
    deterministic tests.
    """
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        raise ValueError("now must include a timezone.")
    current_time = current_time.astimezone(timezone.utc)
    parsed_tasks = [
        task
        if isinstance(task, TaskForPriority)
        else TaskForPriority.model_validate(task)
        for task in tasks
    ]

    ordered = sorted(
        enumerate(parsed_tasks),
        key=lambda item: (
            {"low": 1, "medium": 2, "high": 3, "urgent": 4}[
                _derive_priority(
                    item[1], _deadline_bucket(item[1].due_at, current_time)
                )[0]
            ],
            _urgency_rank(item[1]),
            {"low": 1, "medium": 2, "high": 3}.get(item[1].importance or "", 0),
            _deadline_bucket(item[1].due_at, current_time),
            -item[0],
        ),
        reverse=True,
    )

    results: list[PrioritizedTask] = []
    for rank, (_, task) in enumerate(ordered, start=1):
        priority, reason = _derive_priority(
            task, _deadline_bucket(task.due_at, current_time)
        )
        task_data = task.model_dump()
        task_data.update(
            priority=priority,
            rank=rank,
            priority_reason=reason,
        )
        results.append(PrioritizedTask.model_validate(task_data))
    return results

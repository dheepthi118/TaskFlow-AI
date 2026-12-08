import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Calendar, CheckCircle2, Clock, Circle, ListChecks, Pencil, Plus, Search,
  Trash2,
} from "lucide-react";
import { tasksApi } from "../services/api";
import type { Priority, Task, TaskInput, TaskStatus } from "../types";
import { useToast } from "../context/ToastContext";
import {
  EmptyState, PriorityBadge, Spinner,
} from "../components/ui/Primitives";
import { fmtDate, isOverdue, toLocalInputValue } from "../utils/format";

interface FormState {
  id: number | null;
  title: string;
  description: string;
  category: string;
  priority: Priority;
  status: TaskStatus;
  estimated_minutes: number;
  deadline: string;
  subtasks: string;
}

const EMPTY_FORM: FormState = {
  id: null,
  title: "",
  description: "",
  category: "General",
  priority: "medium",
  status: "pending",
  estimated_minutes: 60,
  deadline: "",
  subtasks: "",
};

const STATUS_TABS: { key: string; label: string }[] = [
  { key: "all", label: "All" },
  { key: "pending", label: "Pending" },
  { key: "in_progress", label: "In progress" },
  { key: "completed", label: "Completed" },
  { key: "overdue", label: "Overdue" },
];

export default function TasksPage() {
  const { toast } = useToast();
  const [searchParams] = useSearchParams();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState(searchParams.get("filter") ?? "all");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("deadline");
  const [form, setForm] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    const params: Record<string, string | number | boolean> = {
      sort_by: sortBy,
      order: "asc",
    };
    if (tab === "overdue") params.overdue = true;
    else if (tab !== "all") params.status = tab;
    if (search.trim()) params.search = search.trim();
    tasksApi
      .list(params)
      .then(setTasks)
      .catch((e) => toast("error", e.message ?? "Failed to load tasks"))
      .finally(() => setLoading(false));
  }, [tab, search, sortBy, toast]);

  useEffect(load, [load]);

  const sorted = useMemo(() => {
    const rank = { high: 0, medium: 1, low: 2 } as const;
    if (sortBy !== "priority") return tasks;
    return [...tasks].sort(
      (a, b) => rank[a.priority] - rank[b.priority] ||
        (a.deadline ?? "").localeCompare(b.deadline ?? ""),
    );
  }, [tasks, sortBy]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form || !form.title.trim()) return;
    setSaving(true);
    const data: TaskInput = {
      title: form.title.trim(),
      description: form.description,
      category: form.category || "General",
      priority: form.priority,
      status: form.status,
      estimated_minutes: Number(form.estimated_minutes) || 60,
      deadline: form.deadline
        ? new Date(form.deadline).toISOString()
        : null,
      subtasks: form.subtasks
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean)
        .map((title) => ({ title })),
    };
    try {
      if (form.id) {
        await tasksApi.update(form.id, data);
        toast("success", "Task updated");
      } else {
        await tasksApi.create(data);
        toast("success", "Task created");
      }
      setForm(null);
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const toggleComplete = async (task: Task) => {
    try {
      await tasksApi.update(task.id, {
        status: task.status === "completed" ? "pending" : "completed",
      });
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Update failed");
    }
  };

  const remove = async (task: Task) => {
    if (!window.confirm(`Delete task "${task.title}"? This cannot be undone.`))
      return;
    try {
      await tasksApi.remove(task.id);
      toast("info", "Task deleted");
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Delete failed");
    }
  };

  const edit = (task: Task) =>
    setForm({
      id: task.id,
      title: task.title,
      description: task.description,
      category: task.category,
      priority: task.priority,
      status: task.status,
      estimated_minutes: task.estimated_minutes,
      deadline: toLocalInputValue(task.deadline),
      subtasks: task.subtasks.map((s) => s.title).join("\n"),
    });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Tasks</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {tasks.length} task{tasks.length === 1 ? "" : "s"} shown
          </p>
        </div>
        <button className="btn-primary" onClick={() => setForm({ ...EMPTY_FORM })}>
          <Plus className="h-4 w-4" /> New task
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1 rounded-lg bg-muted p-1">
          {STATUS_TABS.map((t) => (
            <button
              key={t.key}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                tab === t.key
                  ? "bg-card text-foreground shadow-soft"
                  : "text-muted-foreground hover:text-foreground"
              }`}
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="relative min-w-48 flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            className="input pl-9"
            placeholder="Search tasks…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="input w-44"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
        >
          <option value="deadline">Sort: deadline</option>
          <option value="priority">Sort: priority</option>
          <option value="created">Sort: created</option>
        </select>
      </div>

      {/* Form */}
      {form && (
        <form onSubmit={save} className="card space-y-4 p-5">
          <h2 className="font-semibold">
            {form.id ? "Edit task" : "Create task"}
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-sm font-medium md:col-span-2">
              Title
              <input
                className="input mt-1"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
            </label>
            <label className="text-sm font-medium md:col-span-2">
              Description
              <textarea
                className="input mt-1 min-h-20"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Category
              <input
                className="input mt-1"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Priority
              <select
                className="input mt-1"
                value={form.priority}
                onChange={(e) =>
                  setForm({ ...form, priority: e.target.value as Priority })
                }
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </label>
            <label className="text-sm font-medium">
              Status
              <select
                className="input mt-1"
                value={form.status}
                onChange={(e) =>
                  setForm({ ...form, status: e.target.value as TaskStatus })
                }
              >
                <option value="pending">Pending</option>
                <option value="in_progress">In progress</option>
                <option value="completed">Completed</option>
              </select>
            </label>
            <label className="text-sm font-medium">
              Estimated minutes
              <input
                type="number"
                min={5}
                max={1440}
                className="input mt-1"
                value={form.estimated_minutes}
                onChange={(e) =>
                  setForm({ ...form, estimated_minutes: Number(e.target.value) })
                }
              />
            </label>
            <label className="text-sm font-medium md:col-span-2">
              Deadline
              <input
                type="datetime-local"
                className="input mt-1"
                value={form.deadline}
                onChange={(e) => setForm({ ...form, deadline: e.target.value })}
              />
            </label>
            <label className="text-sm font-medium md:col-span-2">
              Subtasks (one per line)
              <textarea
                className="input mt-1 min-h-16"
                value={form.subtasks}
                onChange={(e) => setForm({ ...form, subtasks: e.target.value })}
                placeholder={"Research topic\nWrite outline"}
              />
            </label>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary" disabled={saving}>
              {saving ? "Saving…" : form.id ? "Save changes" : "Create"}
            </button>
            <button
              type="button"
              className="btn-outline"
              onClick={() => setForm(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* List */}
      {loading ? (
        <Spinner label="Loading tasks…" />
      ) : sorted.length === 0 ? (
        <EmptyState
          icon={<ListChecks className="h-7 w-7" />}
          title="No tasks found"
          description={
            tab === "all"
              ? "Create your first task, or ask the AI assistant to plan your day."
              : "No tasks match this filter."
          }
          action={
            <button className="btn-primary" onClick={() => setForm({ ...EMPTY_FORM })}>
              <Plus className="h-4 w-4" /> New task
            </button>
          }
        />
      ) : (
        <div className="space-y-2.5">
          {sorted.map((task) => {
            const overdue = isOverdue(task.deadline) && task.status !== "completed";
            return (
              <div
                key={task.id}
                className={`card task-row flex flex-col gap-3 p-4 sm:flex-row sm:items-center ${
                  overdue ? "border-destructive/50" : ""
                }`}
              >
                <button
                  className="shrink-0 self-start pt-0.5 text-primary transition-transform hover:scale-110"
                  onClick={() => toggleComplete(task)}
                  title={task.status === "completed" ? "Mark pending" : "Mark complete"}
                >
                  {task.status === "completed" ? (
                    <CheckCircle2 className="h-6 w-6" />
                  ) : (
                    <Circle className="h-6 w-6" />
                  )}
                </button>

                <div className="min-w-0 flex-1">
                  <p
                    className={`font-medium ${
                      task.status === "completed"
                        ? "text-muted-foreground line-through"
                        : ""
                    }`}
                  >
                    {task.title}
                  </p>
                  {task.description && (
                    <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">
                      {task.description}
                    </p>
                  )}
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                    <PriorityBadge priority={task.priority} />
                    <span className="badge bg-muted text-muted-foreground">
                      {task.category}
                    </span>
                    <span className="flex items-center gap-1 text-muted-foreground">
                      <Clock className="h-3 w-3" />
                      {task.estimated_minutes} min
                    </span>
                    {task.deadline && (
                      <span
                        className={`flex items-center gap-1 ${
                          overdue
                            ? "font-semibold text-destructive"
                            : "text-muted-foreground"
                        }`}
                      >
                        <Calendar className="h-3 w-3" />
                        {fmtDate(task.deadline)}
                        {overdue && " · overdue"}
                      </span>
                    )}
                    {task.subtasks.length > 0 && (
                      <span className="text-muted-foreground">
                        {task.subtasks.filter((s) => s.done).length}/
                        {task.subtasks.length} subtasks
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex shrink-0 gap-1.5">
                  <button
                    className="btn-secondary p-2"
                    onClick={() => edit(task)}
                    title="Edit"
                  >
                    <Pencil className="h-4 w-4" />
                  </button>
                  <button
                    className="btn-outline p-2 text-destructive"
                    onClick={() => remove(task)}
                    title="Delete"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

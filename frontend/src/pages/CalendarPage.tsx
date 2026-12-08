import { useCallback, useEffect, useMemo, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import type { EventDropArg } from "@fullcalendar/core";
import { CalendarDays, Pencil, Plus, Trash2 } from "lucide-react";
import { calendarApi } from "../services/api";
import type { CalendarEventItem, EventConflict, EventType } from "../types";
import { useToast } from "../context/ToastContext";
import { Spinner, TypeBadge } from "../components/ui/Primitives";
import { toLocalInputValue } from "../utils/format";

const TYPE_COLORS: Record<string, string> = {
  study: "#E87932",
  work: "#781F27",
  meeting: "#765045",
  personal: "#9B7866",
  break: "#4B3028",
};

interface FormState {
  id: number | null;
  title: string;
  description: string;
  event_type: EventType;
  start_time: string;
  end_time: string;
}

const EMPTY: FormState = {
  id: null,
  title: "",
  description: "",
  event_type: "study",
  start_time: "",
  end_time: "",
};

export default function CalendarPage() {
  const { toast } = useToast();
  const [events, setEvents] = useState<CalendarEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<FormState | null>(null);
  const [conflicts, setConflicts] = useState<EventConflict[]>([]);

  const load = useCallback(() => {
    calendarApi
      .events()
      .then(setEvents)
      .catch((e) => toast("error", e.message ?? "Failed to load events"))
      .finally(() => setLoading(false));
  }, [toast]);

  useEffect(load, [load]);

  const fcEvents = useMemo(
    () =>
      events.map((e) => ({
        id: String(e.id),
        title: e.title,
        start: e.start_time,
        end: e.end_time,
        backgroundColor: TYPE_COLORS[e.event_type] ?? TYPE_COLORS.personal,
        borderColor: TYPE_COLORS[e.event_type] ?? TYPE_COLORS.personal,
        textColor: e.event_type === "study" ? "#171514" : "#F5EBDD",
        extendedProps: { event: e },
      })),
    [events],
  );

  const openCreate = (start?: Date, end?: Date) => {
    const s = start ?? new Date();
    const e = end ?? new Date(s.getTime() + 60 * 60 * 1000);
    setConflicts([]);
    setForm({
      id: null,
      title: "",
      description: "",
      event_type: "study",
      start_time: toLocalInputValue(s.toISOString()),
      end_time: toLocalInputValue(e.toISOString()),
    });
  };

  const openEdit = (event: CalendarEventItem) => {
    setConflicts([]);
    setForm({
      id: event.id,
      title: event.title,
      description: event.description,
      event_type: (event.event_type as EventType) ?? "personal",
      start_time: toLocalInputValue(event.start_time),
      end_time: toLocalInputValue(event.end_time),
    });
  };

  const checkConflicts = async () => {
    if (!form) return;
    try {
      const s = new Date(form.start_time).toISOString();
      const e = new Date(form.end_time).toISOString();
      const list = await calendarApi.conflicts(s, e);
      const relevant = form.id
        ? list.filter((c) => c.event_id !== form.id)
        : list;
      setConflicts(relevant);
    } catch {
      setConflicts([]);
    }
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    if (new Date(form.start_time) >= new Date(form.end_time)) {
      toast("error", "Start time must be before end time.");
      return;
    }
    try {
      const payload = {
        title: form.title,
        description: form.description,
        event_type: form.event_type,
        start_time: new Date(form.start_time).toISOString(),
        end_time: new Date(form.end_time).toISOString(),
        source: "local",
      };
      if (form.id) {
        await calendarApi.update(form.id, payload);
        toast("success", "Event updated");
      } else {
        const res = await calendarApi.create(payload);
        if (res.conflicts.length > 0) {
          setConflicts(res.conflicts);
          toast(
            "error",
            `Conflict with ${res.conflicts.map((c) => c.title).join(", ")} — not saved.`,
          );
          return;
        }
        toast("success", "Event created");
      }
      setForm(null);
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Save failed");
    }
  };

  const remove = async (id: number) => {
    if (!window.confirm("Delete this event?")) return;
    try {
      await calendarApi.remove(id);
      toast("info", "Event deleted");
      setForm(null);
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Delete failed");
    }
  };

  const onDrop = async (info: EventDropArg) => {
    const id = Number(info.event.id);
    try {
      await calendarApi.update(id, {
        start_time: info.event.start?.toISOString(),
        end_time: info.event.end?.toISOString(),
      });
      toast("success", "Event moved");
      load();
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Move failed");
      info.revert();
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Calendar</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Monthly, weekly and daily views. Draggable events. Conflict detection
            before saving.
          </p>
        </div>
        <button className="btn-primary" onClick={() => openCreate()}>
          <Plus className="h-4 w-4" /> New event
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="card p-4">
          {loading ? (
            <Spinner label="Loading calendar…" />
          ) : (
            <FullCalendar
              plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
              initialView="dayGridMonth"
              headerToolbar={{
                left: "prev,next today",
                center: "title",
                right: "dayGridMonth,timeGridWeek,timeGridDay",
              }}
              events={fcEvents}
              editable
              droppable
              eventDrop={onDrop}
              eventClick={(info) => {
                const event = info.event.extendedProps.event as CalendarEventItem;
                if (event) openEdit(event);
              }}
              dateClick={(info) => openCreate(info.date)}
              height="auto"
            />
          )}
        </div>

        <div className="space-y-4">
          {form ? (
            <form onSubmit={save} className="card space-y-3 p-4">
              <h2 className="font-semibold">
                {form.id ? "Edit event" : "New event"}
              </h2>
              <input
                className="input"
                placeholder="Title"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
              <textarea
                className="input min-h-16"
                placeholder="Description"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
              <select
                className="input"
                value={form.event_type}
                onChange={(e) =>
                  setForm({ ...form, event_type: e.target.value as EventType })
                }
              >
                <option value="study">Study</option>
                <option value="work">Work</option>
                <option value="meeting">Meeting</option>
                <option value="personal">Personal</option>
              </select>
              <label className="text-xs font-medium">
                Start
                <input
                  type="datetime-local"
                  className="input mt-1"
                  value={form.start_time}
                  onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                  onBlur={checkConflicts}
                />
              </label>
              <label className="text-xs font-medium">
                End
                <input
                  type="datetime-local"
                  className="input mt-1"
                  value={form.end_time}
                  onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                  onBlur={checkConflicts}
                />
              </label>

              {conflicts.length > 0 && (
                <div className="rounded-lg bg-destructive/10 p-3 text-xs text-destructive">
                  <p className="font-semibold">Conflicts detected:</p>
                  <ul className="mt-1 list-inside list-disc">
                    {conflicts.map((c) => (
                      <li key={c.event_id}>
                        {c.title} ({new Date(c.start_time).toLocaleString()})
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex gap-2">
                <button type="submit" className="btn-primary flex-1">
                  {form.id ? "Save" : "Create"}
                </button>
                {form.id && (
                  <button
                    type="button"
                    className="btn-danger"
                    onClick={() => remove(form.id!)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
                <button
                  type="button"
                  className="btn-outline"
                  onClick={() => setForm(null)}
                >
                  Cancel
                </button>
              </div>
            </form>
          ) : (
            <div className="card p-4">
              <h3 className="text-sm font-semibold">Upcoming events</h3>
              <ul className="mt-3 space-y-2.5">
                {events
                  .filter((e) => new Date(e.end_time) >= new Date())
                  .sort((a, b) => a.start_time.localeCompare(b.start_time))
                  .slice(0, 8)
                  .map((e) => (
                    <li
                      key={e.id}
                      className="flex items-center gap-2.5 rounded-lg border p-2.5"
                    >
                      <span
                        className="h-8 w-1.5 shrink-0 rounded-full"
                        style={{ background: TYPE_COLORS[e.event_type] ?? TYPE_COLORS.personal }}
                      />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium">{e.title}</p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(e.start_time).toLocaleString(undefined, {
                            day: "numeric", month: "short",
                            hour: "2-digit", minute: "2-digit",
                          })}
                        </p>
                      </div>
                      <TypeBadge type={e.event_type} />
                      <button
                        className="btn-outline p-1.5"
                        onClick={() => openEdit(e)}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                {events.filter((e) => new Date(e.end_time) >= new Date()).length === 0 && (
                  <li className="flex flex-col items-center gap-2 py-6 text-center text-sm text-muted-foreground">
                    <CalendarDays className="h-6 w-6" />
                    No upcoming events. Click a day on the calendar to add one.
                  </li>
                )}
              </ul>
            </div>
          )}

          <div className="card p-4">
            <h3 className="text-sm font-semibold">Legend</h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {Object.entries(TYPE_COLORS).map(([type, color]) => (
                <span key={type} className="flex items-center gap-1.5 text-xs">
                  <span
                    className="h-3 w-3 rounded"
                    style={{ background: color }}
                  />
                  {type}
                </span>
              ))}
            </div>
            <p className="mt-3 text-xs text-muted-foreground">
              Events are stored locally (mock calendar). The architecture keeps a
              <code className="mx-1 rounded bg-muted px-1">source</code> field
              ready for a Google Calendar sandbox integration.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

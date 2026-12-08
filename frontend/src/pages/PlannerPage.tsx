import { useCallback, useEffect, useState } from "react";
import {
  Coffee, GraduationCap, RefreshCw, Sparkles, Sun,
  Users, Briefcase, Clock,
} from "lucide-react";
import { plannerApi } from "../services/api";
import type { DailyPlan } from "../types";
import { useToast } from "../context/ToastContext";
import { EmptyState, Spinner } from "../components/ui/Primitives";

const TYPE_META: Record<string, { icon: React.ReactNode; classes: string; label: string }> = {
  study: {
    icon: <GraduationCap className="h-4 w-4" />,
    classes: "border-l-primary bg-primary/10",
    label: "Study session",
  },
  work: {
    icon: <Briefcase className="h-4 w-4" />,
    classes: "border-l-destructive bg-destructive/10",
    label: "Work session",
  },
  meeting: {
    icon: <Users className="h-4 w-4" />,
    classes: "border-l-[#765045] bg-muted",
    label: "Meeting",
  },
  break: {
    icon: <Coffee className="h-4 w-4" />,
    classes: "border-l-muted-foreground bg-muted/60",
    label: "Break",
  },
  personal: {
    icon: <Sun className="h-4 w-4" />,
    classes: "border-l-[#9B7866] bg-card",
    label: "Personal",
  },
};

const PARTS = [
  { key: "morning", label: "Morning", icon: Sun },
  { key: "afternoon", label: "Afternoon", icon: Clock },
  { key: "evening", label: "Evening", icon: Sun },
];

export default function PlannerPage() {
  const { toast } = useToast();
  const [plan, setPlan] = useState<DailyPlan | null>(null);
  const [loading, setLoading] = useState(false);
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));

  const generate = useCallback(
    (targetDate?: string) => {
      setLoading(true);
      plannerApi
        .generate(targetDate || date)
        .then((p) => {
          setPlan(p);
          toast(
            "success",
            `Plan generated: ${p.blocks.length} block${p.blocks.length === 1 ? "" : "s"}.`,
          );
        })
        .catch((e) =>
          toast("error", e instanceof Error ? e.message : "Generation failed"),
        )
        .finally(() => setLoading(false));
    },
    [date, toast],
  );

  useEffect(() => {
    plannerApi
      .today()
      .then(setPlan)
      .catch(() => undefined);
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Daily Planner</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            The agent packs pending tasks into your free time — no overlaps,
            with breaks and existing events respected.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="date"
            className="input w-44"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
          <button
            className="btn-primary"
            onClick={() => generate()}
            disabled={loading}
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            {loading ? "Planning…" : "Generate plan"}
          </button>
        </div>
      </div>

      {loading && !plan ? (
        <Spinner label="The agent is building your schedule…" />
      ) : !plan || plan.blocks.length === 0 ? (
        <EmptyState
          icon={<Sparkles className="h-7 w-7" />}
          title="No plan yet"
          description="Generate a plan and the agent will schedule your pending tasks, study sessions, breaks and meetings around existing events."
          action={
            <button className="btn-primary" onClick={() => generate()}>
              Generate plan
            </button>
          }
        />
      ) : (
        <>
          <p className="text-sm text-muted-foreground">
            Plan for <strong>{plan.date}</strong> — {plan.blocks.length} blocks
            {plan.unscheduled.length > 0 && `, ${plan.unscheduled.length} task(s) didn't fit`}.
          </p>

          <div className="grid gap-4 lg:grid-cols-3">
            {PARTS.map((part) => {
              const blocks = plan.blocks.filter((b) => b.part === part.key);
              return (
                <div key={part.key} className="card p-5">
                  <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold">
                    <part.icon className="h-4 w-4 text-primary" />
                    {part.label}
                  </h3>
                  {blocks.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      Nothing scheduled.
                    </p>
                  ) : (
                    <ul className="space-y-2.5">
                      {blocks.map((b, i) => {
                        const meta = TYPE_META[b.block_type] ?? TYPE_META.personal;
                        return (
                          <li
                            key={i}
                            className={`rounded-lg border-l-4 p-3 ${meta.classes}`}
                          >
                            <div className="flex items-center justify-between text-xs text-muted-foreground">
                              <span className="font-semibold">
                                {b.start} – {b.end}
                              </span>
                              <span className="flex items-center gap-1">
                                {meta.icon}
                                {meta.label}
                              </span>
                            </div>
                            <p className="mt-1 text-sm font-medium">{b.title}</p>
                            {b.reason && (
                              <p className="mt-0.5 text-[11px] text-muted-foreground">
                                {b.reason}
                              </p>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>

          {(plan.unscheduled.length > 0 || plan.notes.length > 0) && (
            <div className="card space-y-3 p-5">
              <h3 className="text-sm font-semibold">Notes from the agent</h3>
              {plan.unscheduled.length > 0 && (
                <div>
                  <p className="text-xs font-medium text-muted-foreground">
                    Unscheduled tasks:
                  </p>
                  <ul className="mt-1 list-inside list-disc text-sm">
                    {plan.unscheduled.map((u) => (
                      <li key={u.task_id}>
                        {u.title} ({u.unplaced_minutes} min left)
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {plan.notes.map((n, i) => (
                <p key={i} className="text-sm text-muted-foreground">
                  • {n}
                </p>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

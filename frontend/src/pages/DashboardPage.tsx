import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity, AlarmClock, CalendarClock, CheckCircle2, ClipboardList,
  Clock, Sparkles, TrendingUp,
} from "lucide-react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie,
  PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { dashboardApi } from "../services/api";
import type { DashboardData } from "../types";
import {
  EmptyState, PriorityBadge, Spinner, StatCard,
} from "../components/ui/Primitives";
import { fmtDate, fmtDateTime, isOverdue } from "../utils/format";

const PRIORITY_COLORS = ["#781F27", "#E87932", "#F5EBDD"];

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    dashboardApi
      .get()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner label="Loading your dashboard…" />;
  if (error)
    return (
      <EmptyState
        title="Could not load the dashboard"
        description={error}
        icon={<Activity className="h-6 w-6" />}
      />
    );
  if (!data) return null;

  const completionRate =
    data.total_tasks > 0
      ? Math.round((data.completed_tasks / data.total_tasks) * 100)
      : 0;

  const pieData = Object.entries(data.priority_breakdown).map(
    ([name, value]) => ({ name, value }),
  );

  return (
    <div className="space-y-6">
      <div className="dashboard-hero flex flex-wrap items-center justify-between gap-5">
        <div className="relative z-10 max-w-2xl">
          <p className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-primary">
            <span className="h-1.5 w-1.5 rounded-full bg-primary" />
            Your daily brief
          </p>
          <h1 className="max-w-xl text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
            A little more focus. <span className="text-primary">A lot more flow.</span>
          </h1>
          <p className="mt-3 max-w-lg text-sm leading-relaxed text-muted-foreground">
            A clear view of your tasks, schedule, and the progress you have made.
          </p>
        </div>
        <div className="relative z-10 flex items-center gap-4">
          <div className="hidden text-right sm:block">
            <p className="text-xs font-medium uppercase tracking-[0.16em] text-muted-foreground">
              Workspace
            </p>
            <p className="mt-1 text-sm font-semibold">Ready when you are</p>
          </div>
          <Link to="/assistant" className="btn-primary">
            <Sparkles className="h-4 w-4" />
            Ask your assistant
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total tasks" value={data.total_tasks} icon={<ClipboardList className="h-5 w-5" />}
        />
        <StatCard
          label="Completed" value={data.completed_tasks}
          hint={`${completionRate}% completion rate`} progress={completionRate}
          icon={<CheckCircle2 className="h-5 w-5" />}
        />
        <StatCard
          label="Pending" value={data.pending_tasks} icon={<Clock className="h-5 w-5" />}
        />
        <StatCard
          label="Overdue" value={data.overdue_tasks} icon={<AlarmClock className="h-5 w-5" />}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="card p-5 lg:col-span-2">
          <h3 className="mb-4 text-sm font-semibold">
            <TrendingUp className="mr-1.5 inline h-4 w-4 text-primary" />
            Task completion — last 7 days
          </h3>
          {data.completion_by_day.some((d) => d.completed > 0) ? (
            <ResponsiveContainer width="100%" height={220}>
              <AreaChart data={data.completion_by_day}>
                <defs>
                  <linearGradient id="colorDone" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#E87932" stopOpacity={0.38} />
                    <stop offset="100%" stopColor="#E87932" stopOpacity={0.03} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.15} />
                <XAxis
                  dataKey="date"
                  tickFormatter={(d: string) => d.slice(5)}
                  fontSize={12}
                />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Area
                  type="monotone" dataKey="completed" stroke="#E87932"
                  fill="url(#colorDone)" strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-12 text-center text-sm text-muted-foreground">
              No completions recorded yet — complete a task to see the trend.
            </p>
          )}
        </div>

        <div className="card p-5">
          <h3 className="mb-4 text-sm font-semibold">Pending by priority</h3>
          {pieData.some((p) => p.value > 0) ? (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={3}>
                  {pieData.map((_, i) => (
                    <Cell key={i} fill={PRIORITY_COLORS[i % PRIORITY_COLORS.length]} />
                  ))}
                </Pie>
                <Legend />
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-12 text-center text-sm text-muted-foreground">
              No pending tasks.
            </p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="card p-5">
          <h3 className="mb-3 text-sm font-semibold">
            <CalendarClock className="mr-1.5 inline h-4 w-4 text-primary" />
            Today's schedule
          </h3>
          {data.today_events.length === 0 ? (
            <p className="py-6 text-sm text-muted-foreground">
              Nothing scheduled today.{" "}
              <Link className="text-primary hover:underline" to="/planner">
                Generate a plan
              </Link>
              .
            </p>
          ) : (
            <ul className="space-y-2.5">
              {data.today_events.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="truncate font-medium">{e.title}</span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {new Date(e.start).toLocaleTimeString(undefined, {
                      hour: "2-digit", minute: "2-digit",
                    })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card p-5">
          <h3 className="mb-3 text-sm font-semibold">Upcoming deadlines</h3>
          {data.upcoming_deadlines.length === 0 ? (
            <p className="py-6 text-sm text-muted-foreground">
              No upcoming deadlines.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {data.upcoming_deadlines.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="truncate">{t.title}</span>
                  <span className="flex shrink-0 items-center gap-1.5 text-xs text-muted-foreground">
                    <PriorityBadge priority={t.priority} />
                    {fmtDate(t.deadline)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {data.overdue_list.length > 0 && (
          <div className="card border-destructive/40 p-5">
            <h3 className="mb-3 text-sm font-semibold text-destructive">
              Overdue tasks
            </h3>
            <ul className="space-y-2.5">
              {data.overdue_list.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="truncate">{t.title}</span>
                  <span className="shrink-0 text-xs text-destructive">
                    {fmtDate(t.deadline)}
                  </span>
                </li>
              ))}
            </ul>
            <Link
              to="/tasks?filter=overdue"
              className="mt-3 inline-block text-xs font-medium text-primary hover:underline"
            >
              View all overdue →
            </Link>
          </div>
        )}
      </div>

      <div className="card p-5">
        <h3 className="mb-3 text-sm font-semibold">Recent activity</h3>
        {data.recent_activities.length === 0 ? (
          <p className="py-6 text-sm text-muted-foreground">
            Activity will appear here as you and the agent work.
          </p>
        ) : (
          <ul className="divide-y">
            {data.recent_activities.map((a) => (
              <li key={a.id} className="flex items-center gap-3 py-2.5 text-sm">
                <span
                  className={`badge ${
                    a.actor === "agent"
                      ? "bg-primary/15 text-primary"
                      : "bg-muted text-muted-foreground"
                  }`}
                >
                  {a.actor}
                </span>
                <span className="font-medium">{a.action.replace(/_/g, " ")}</span>
                {a.detail && (
                  <span className="truncate text-xs text-muted-foreground">
                    {a.detail}
                  </span>
                )}
                <span className="ml-auto shrink-0 text-xs text-muted-foreground">
                  {fmtDateTime(a.at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

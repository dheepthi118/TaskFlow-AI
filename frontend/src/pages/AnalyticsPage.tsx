import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { BarChart3, Folder, TrendingUp } from "lucide-react";
import { dashboardApi } from "../services/api";
import type { AnalyticsData, DashboardData } from "../types";
import { EmptyState, Spinner, StatCard } from "../components/ui/Primitives";

const PRIORITY_COLORS = ["#781F27", "#E87932", "#F5EBDD"];

export default function AnalyticsPage() {
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [dash, setDash] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([dashboardApi.analytics(), dashboardApi.get()])
      .then(([a, d]) => {
        setAnalytics(a);
        setDash(d);
      })
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Failed to load analytics"),
      )
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner label="Crunching your productivity data…" />;
  if (error)
    return <EmptyState title="Could not load analytics" description={error} />;
  if (!analytics || !dash) return null;

  const completionRate =
    dash.total_tasks > 0
      ? Math.round((dash.completed_tasks / dash.total_tasks) * 100)
      : 0;

  const trend = Object.values(
    analytics.productivity_trend.reduce<Record<string, { date: string; count: number }>>(
      (acc, t) => {
        acc[t.date] = acc[t.date] ?? { date: t.date, count: 0 };
        acc[t.date].count += t.count;
        return acc;
      },
      {},
    ),
  );

  const pieData = Object.entries(analytics.priority_breakdown).map(
    ([name, value]) => ({ name, value }),
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Productivity statistics computed from your real task data.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard
          label="Completion rate" value={`${completionRate}%`}
          hint={`${dash.completed_tasks} of ${dash.total_tasks} tasks`}
          icon={<TrendingUp className="h-5 w-5" />}
        />
        <StatCard
          label="Overdue" value={dash.overdue_tasks} icon={<BarChart3 className="h-5 w-5" />}
        />
        <StatCard
          label="Categories used"
          value={analytics.category_breakdown.length}
          icon={<Folder className="h-5 w-5" />}
        />
      </div>

      <div className="card p-5">
        <h3 className="mb-4 text-sm font-semibold">
          Weekly productivity (last 4 weeks)
        </h3>
        {analytics.weekly_completion.some((w) => w.completed > 0 || w.created > 0) ? (
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={analytics.weekly_completion}>
              <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.15} />
              <XAxis dataKey="week" fontSize={12} />
              <YAxis allowDecimals={false} fontSize={12} />
              <Tooltip />
              <Legend />
              <Bar dataKey="created" name="Created" fill="#781F27" radius={[4, 4, 0, 0]} />
              <Bar dataKey="completed" name="Completed" fill="#E87932" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="py-10 text-center text-sm text-muted-foreground">
            Not enough history yet — create and complete tasks to build the chart.
          </p>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <h3 className="mb-4 text-sm font-semibold">Pending by priority</h3>
          {pieData.some((p) => p.value > 0) ? (
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie
                  data={pieData} dataKey="value" nameKey="name"
                  innerRadius={55} outerRadius={85} paddingAngle={3}
                >
                  {pieData.map((_, i) => (
                    <Cell key={i} fill={PRIORITY_COLORS[i % PRIORITY_COLORS.length]} />
                  ))}
                </Pie>
                <Legend />
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-10 text-center text-sm text-muted-foreground">
              No pending tasks.
            </p>
          )}
        </div>

        <div className="card p-5">
          <h3 className="mb-4 text-sm font-semibold">
            Completion trend (cumulative by day)
          </h3>
          {trend.length > 1 ? (
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.15} />
                <XAxis dataKey="date" fontSize={12} />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Line type="monotone" dataKey="count" stroke="#E87932" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-10 text-center text-sm text-muted-foreground">
              Complete a few tasks to see the trend.
            </p>
          )}
        </div>
      </div>

      <div className="card p-5">
        <h3 className="mb-4 text-sm font-semibold">Tasks by category</h3>
        {analytics.category_breakdown.length > 0 ? (
          <ResponsiveContainer width="100%" height={220}>
            <BarChart
              data={analytics.category_breakdown}
              layout="vertical"
            >
              <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.15} />
              <XAxis type="number" allowDecimals={false} fontSize={12} />
              <YAxis type="category" dataKey="category" width={110} fontSize={12} />
              <Tooltip />
              <Bar dataKey="count" fill="#781F27" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="py-10 text-center text-sm text-muted-foreground">
            No categories yet.
          </p>
        )}
      </div>
    </div>
  );
}

import type { ReactNode } from "react";
import { Loader2 } from "lucide-react";

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 py-16 text-muted-foreground">
      <Loader2 className="h-6 w-6 animate-spin text-primary" />
      {label && <p className="text-sm">{label}</p>}
    </div>
  );
}

export function EmptyState({
  icon, title, description, action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-xl border border-dashed py-16 px-6 text-center">
      {icon && <div className="rounded-full bg-accent p-4 text-primary">{icon}</div>}
      <h3 className="text-base font-semibold">{title}</h3>
      <p className="max-w-sm text-sm text-muted-foreground">{description}</p>
      {action}
    </div>
  );
}

export function PageHeader({
  title, subtitle, actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {subtitle && (
          <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

const priorityColors: Record<string, string> = {
  high: "bg-destructive/20 text-foreground",
  medium: "bg-primary/15 text-primary",
  low: "bg-muted text-muted-foreground",
};

const typeColors: Record<string, string> = {
  study: "bg-primary/15 text-primary",
  work: "bg-destructive/20 text-foreground",
  meeting: "bg-accent text-foreground",
  personal: "bg-muted text-muted-foreground",
  break: "bg-card text-muted-foreground",
};

export function PriorityBadge({ priority }: { priority: string }) {
  return (
    <span className={`badge ${priorityColors[priority] ?? priorityColors.medium}`}>
      {priority}
    </span>
  );
}

export function TypeBadge({ type }: { type: string }) {
  return (
    <span className={`badge ${typeColors[type] ?? typeColors.personal}`}>
      {type}
    </span>
  );
}

export function StatCard({
  label, value, hint, icon, progress,
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon?: ReactNode;
  progress?: number;
}) {
  return (
    <div className="card stat-card p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm text-muted-foreground">{label}</p>
          <p className="mt-1.5 text-3xl font-bold tracking-tight">{value}</p>
          {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
        </div>
        {icon && (
          <div className="rounded-xl border border-primary/15 bg-primary/10 p-2.5 text-primary">{icon}</div>
        )}
      </div>
      {progress !== undefined && (
        <div
          className="stat-progress mt-4 h-1.5 overflow-hidden rounded-full bg-muted"
          role="progressbar"
          aria-label={label}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.min(100, Math.max(0, progress))}
        >
          <div
            className="stat-progress__fill h-full rounded-full bg-primary"
            style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
          />
        </div>
      )}
    </div>
  );
}

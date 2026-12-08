/**
 * Normalise an ISO string from the backend.
 *
 * SQLite stores datetimes without a timezone suffix.  The backend service
 * layer stamps tzinfo=UTC and ReminderOut validator ensures Z is present,
 * but as a defensive belt-and-suspenders measure we also normalise on the
 * frontend: if a string has no Z and no explicit offset, we append Z so
 * the browser always interprets it as UTC and converts to local time.
 */
function normaliseISO(iso: string): string {
  if (iso.endsWith("Z")) return iso;
  if (/[+-]\d{2}:\d{2}$/.test(iso)) return iso;
  return iso + "Z";
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(normaliseISO(iso));
  return d.toLocaleDateString(undefined, {
    day: "numeric", month: "short", year: "numeric",
  });
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const n = normaliseISO(iso);
  const d = new Date(n);
  return `${fmtDate(n)} · ${d.toLocaleTimeString(undefined, {
    hour: "2-digit", minute: "2-digit",
  })}`;
}

export function fmtTime(iso: string): string {
  return new Date(normaliseISO(iso)).toLocaleTimeString(undefined, {
    hour: "2-digit", minute: "2-digit",
  });
}

export function isOverdue(iso: string | null): boolean {
  if (!iso) return false;
  return new Date(normaliseISO(iso)) < new Date();
}

export function relativeTime(iso: string): string {
  const diffMs = new Date(normaliseISO(iso)).getTime() - Date.now();
  const abs = Math.abs(diffMs);
  const minutes = Math.round(abs / 60000);
  const hours = Math.round(abs / 3600000);
  const days = Math.round(abs / 86400000);
  let text: string;
  if (minutes < 60) text = `${minutes} min`;
  else if (hours < 24) text = `${hours} h`;
  else text = `${days} d`;
  return diffMs < 0 ? `${text} ago` : `in ${text}`;
}

export function toLocalInputValue(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(normaliseISO(iso));
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function capitalise(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

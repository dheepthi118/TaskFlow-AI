/**
 * useReminderNotifications
 *
 * Polls /api/reminders?due=true every minute.  For each reminder that becomes
 * due and hasn't already been notified this session:
 *   1. Fires a browser Notification (if permission granted).
 *   2. Calls the supplied toast callback (in-app alert).
 *
 * Deduplication is kept in a module-level Set so it survives re-renders but
 * resets on a full page reload (acceptable: the backend marks reminders as
 * delivered so they won't appear in the due list again anyway).
 *
 * Permission is requested once, lazily, on the first due reminder — not at
 * mount — to satisfy browser UX guidelines (must be in response to user
 * gesture or relevant context).
 */
import { useCallback, useEffect, useRef } from "react";
import { remindersApi } from "../services/api";
import type { ToastKind } from "../context/ToastContext";

const notified = new Set<number>();          // reminder IDs notified this session
const POLL_MS  = 60_000;                     // 1 minute — matches backend scheduler

type ToastFn = (kind: ToastKind, message: string) => void;

export function useReminderNotifications(toast: ToastFn, enabled = true) {
  // Track permission so we only call requestPermission() once per session.
  const permRef = useRef<NotificationPermission>(
    "Notification" in window ? Notification.permission : "denied",
  );

  const requestPermissionOnce = useCallback(async () => {
    if (!("Notification" in window)) return;
    if (permRef.current === "default") {
      permRef.current = await Notification.requestPermission();
    }
  }, []);

  const fireBrowserNotification = useCallback((title: string, body: string) => {
    if (!("Notification" in window)) return;
    if (permRef.current !== "granted") return;
    try {
      new Notification(`⏰ ${title}`, {
        body: body || "Reminder from TaskFlow AI",
        icon: "/favicon.ico",
        tag: `taskflow-reminder-${title}`,   // tag deduplicates at the browser level
        requireInteraction: false,
      });
    } catch {
      // Some environments block the Notification constructor — ignore silently.
    }
  }, []);

  const checkDue = useCallback(async () => {
    if (!enabled) return;
    try {
      const due = await remindersApi.list({ due: true });
      if (due.length === 0) return;

      // Request permission on the first due batch (happens inside a timer
      // callback, which most browsers allow after the first user interaction).
      await requestPermissionOnce();

      for (const r of due) {
        if (notified.has(r.id)) continue;
        notified.add(r.id);

        // In-app toast (always shown when app is open)
        toast("info", `⏰ Reminder: ${r.title}${r.message ? ` — ${r.message}` : ""}`);

        // Browser notification (shown even on other tabs)
        fireBrowserNotification(r.title, r.message ?? "");
      }
    } catch {
      // Network errors during polling are silently ignored — the page will
      // retry next interval.
    }
  }, [enabled, toast, requestPermissionOnce, fireBrowserNotification]);

  useEffect(() => {
    if (!enabled) return;
    checkDue();                                   // run immediately on mount
    const id = setInterval(checkDue, POLL_MS);
    return () => clearInterval(id);
  }, [enabled, checkDue]);
}

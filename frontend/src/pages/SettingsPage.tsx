import { useEffect, useState } from "react";
import { Brain, Save, Settings2, Trash2, User } from "lucide-react";
import { authApi, memoryApi, prefsApi } from "../services/api";
import type { Preferences, User as UserType } from "../types";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { Spinner } from "../components/ui/Primitives";
import { fmtDate } from "../utils/format";

interface MemoryItem {
  id: number;
  kind: string;
  content: string;
  created_at: string;
}

export default function SettingsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [newMemory, setNewMemory] = useState("");

  const load = () => {
    Promise.all([prefsApi.get(), memoryApi.list()])
      .then(([p, m]) => {
        setPrefs(p);
        setMemories(m);
        setName(user?.full_name ?? "");
      })
      .catch((e) =>
        toast("error", e instanceof Error ? e.message : "Failed to load settings"),
      )
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const savePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prefs) return;
    setSaving(true);
    try {
      const updated = await prefsApi.update(prefs);
      setPrefs(updated);
      toast("success", "Preferences saved — the planner will use them");
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await authApi.updateMe({
        full_name: name,
        ...(password ? { password } : {}),
      });
      setPassword("");
      toast("success", "Profile updated");
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Update failed");
    }
  };

  const addMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMemory.trim()) return;
    try {
      await memoryApi.add(newMemory.trim());
      setNewMemory("");
      setMemories(await memoryApi.list());
      toast("success", "Memory saved");
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Failed");
    }
  };

  const removeMemory = async (id: number) => {
    await memoryApi.remove(id).catch(() => undefined);
    setMemories((ms) => ms.filter((m) => m.id !== id));
    toast("info", "Memory deleted");
  };

  if (loading) return <Spinner label="Loading settings…" />;
  if (!prefs) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Profile, agent preferences and long-term memory. Your data is
          isolated to your account.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Profile */}
        <form onSubmit={saveProfile} className="card space-y-4 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <User className="h-4 w-4 text-primary" /> Profile
          </h2>
          <label className="text-sm font-medium">
            Full name
            <input
              className="input mt-1"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <label className="text-sm font-medium">
            New password (leave blank to keep)
            <input
              type="password"
              className="input mt-1"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Min 8 characters"
            />
          </label>
          <p className="text-xs text-muted-foreground">
            Signed in as {user?.email} · member since{" "}
            {user ? fmtDate(user.created_at) : "—"}
          </p>
          <button type="submit" className="btn-primary">
            Save profile
          </button>
        </form>

        {/* Preferences */}
        <form onSubmit={savePrefs} className="card space-y-4 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Settings2 className="h-4 w-4 text-primary" /> Agent preferences
          </h2>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-sm font-medium">
              Work start
              <input
                type="time"
                className="input mt-1"
                value={prefs.work_start}
                onChange={(e) => setPrefs({ ...prefs, work_start: e.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Work end
              <input
                type="time"
                className="input mt-1"
                value={prefs.work_end}
                onChange={(e) => setPrefs({ ...prefs, work_end: e.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Meeting length (min)
              <input
                type="number"
                className="input mt-1"
                value={prefs.preferred_meeting_minutes}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    preferred_meeting_minutes: Number(e.target.value),
                  })
                }
              />
            </label>
            <label className="text-sm font-medium">
              Break length (min)
              <input
                type="number"
                className="input mt-1"
                value={prefs.break_minutes}
                onChange={(e) =>
                  setPrefs({ ...prefs, break_minutes: Number(e.target.value) })
                }
              />
            </label>
            <label className="text-sm font-medium">
              Max focus block (min)
              <input
                type="number"
                className="input mt-1"
                value={prefs.max_focus_block_minutes}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    max_focus_block_minutes: Number(e.target.value),
                  })
                }
              />
            </label>
            <label className="text-sm font-medium">
              Daily study goal (min)
              <input
                type="number"
                className="input mt-1"
                value={prefs.study_goal_minutes_per_day}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    study_goal_minutes_per_day: Number(e.target.value),
                  })
                }
              />
            </label>
          </div>
          <div className="flex gap-6 text-sm">
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[hsl(var(--primary))]"
                checked={prefs.morning_person}
                onChange={(e) =>
                  setPrefs({ ...prefs, morning_person: e.target.checked })
                }
              />
              Morning person
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[hsl(var(--primary))]"
                checked={prefs.weekend_study}
                onChange={(e) =>
                  setPrefs({ ...prefs, weekend_study: e.target.checked })
                }
              />
              Weekend study
            </label>
          </div>
          <label className="text-sm font-medium">
            Scheduling notes
            <textarea
              className="input mt-1 min-h-16"
              value={prefs.notes}
              onChange={(e) => setPrefs({ ...prefs, notes: e.target.value })}
              placeholder="e.g. No meetings before 10:00"
            />
          </label>
          <button type="submit" className="btn-primary" disabled={saving}>
            <Save className="h-4 w-4" />
            {saving ? "Saving…" : "Save preferences"}
          </button>
        </form>
      </div>

      {/* Long-term memory */}
      <div className="card p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <Brain className="h-4 w-4 text-primary" /> Long-term memory
        </h2>
        <p className="mt-1 text-xs text-muted-foreground">
          Facts the agent has learned from your conversations. You can view, add
          and delete them. Sensitive personal data is never required or stored.
        </p>

        <form onSubmit={addMemory} className="mt-4 flex gap-2">
          <input
            className="input"
            placeholder="e.g. Prefers short meetings before noon"
            value={newMemory}
            onChange={(e) => setNewMemory(e.target.value)}
          />
          <button type="submit" className="btn-primary shrink-0">
            Add
          </button>
        </form>

        {memories.length === 0 ? (
          <p className="mt-4 rounded-lg border border-dashed p-4 text-center text-sm text-muted-foreground">
            No memories yet. Tell the assistant things like “I work 9 to 6” or
            “I prefer 15-minute breaks” and it will remember.
          </p>
        ) : (
          <ul className="mt-4 space-y-2">
            {memories.map((m) => (
              <li
                key={m.id}
                className="flex items-center gap-3 rounded-lg border p-3 text-sm"
              >
                <span className="badge bg-accent text-accent-foreground">
                  {m.kind}
                </span>
                <span className="flex-1">{m.content}</span>
                <span className="text-xs text-muted-foreground">
                  {fmtDate(m.created_at)}
                </span>
                <button
                  className="btn-outline p-1.5 text-destructive"
                  onClick={() => removeMemory(m.id)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

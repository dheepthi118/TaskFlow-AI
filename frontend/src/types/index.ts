export interface User {
  id: number;
  email: string;
  full_name: string;
  created_at: string;
}

export type Priority = "high" | "medium" | "low";
export type TaskStatus = "pending" | "in_progress" | "completed";

export interface Subtask {
  id: number;
  title: string;
  done: boolean;
}

export interface Task {
  id: number;
  title: string;
  description: string;
  category: string;
  priority: Priority;
  status: TaskStatus;
  estimated_minutes: number;
  deadline: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  subtasks: Subtask[];
}

export interface TaskInput {
  title: string;
  description?: string;
  category?: string;
  priority?: Priority;
  status?: TaskStatus;
  estimated_minutes?: number;
  deadline?: string | null;
  subtasks?: { title: string; done?: boolean }[];
}

export type EventType = "study" | "work" | "meeting" | "personal" | "break";

export interface CalendarEventItem {
  id: number;
  title: string;
  description: string;
  event_type: EventType | string;
  start_time: string;
  end_time: string;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface EventConflict {
  event_id: number;
  title: string;
  start_time: string;
  end_time: string;
}

export interface EmailDraftItem {
  id: number;
  subject: string;
  to: string;
  body: string;
  tone: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface NoteItem {
  id: number;
  title: string;
  content: string;
  summary: string | null;
  key_points: string[] | null;
  created_at: string;
  updated_at: string;
  is_pdf: boolean;
  document_filename: string | null;
  document_size_bytes: number | null;
  document_summary: DocumentSummary | null;
}

export interface DocumentSummary {
  overview: string;
  summary: string;
  important_points: string[];
  key_takeaways: string[];
  action_items: string[];
  deadlines: string[];
}

export interface DocumentAnswer {
  answer: string;
  not_found: boolean;
  evidence: { page: number; quote: string }[];
}

export interface SummaryResult {
  summary: string;
  key_points: string[];
  action_items: string[];
  action_item_count: number;
}

export interface ReminderItem {
  id: number;
  title: string;
  message: string;
  kind: string;
  remind_at: string;
  delivered: boolean;
  created_at: string;
}

export interface Preferences {
  work_start: string;
  work_end: string;
  preferred_meeting_minutes: number;
  break_minutes: number;
  max_focus_block_minutes: number;
  morning_person: boolean;
  study_goal_minutes_per_day: number;
  weekend_study: boolean;
  notes: string;
  updated_at?: string;
}

export interface Approval {
  id: number;
  action_type: string;
  tool_name: string;
  description: string;
  payload: Record<string, unknown>;
  status: string;
  result: Record<string, unknown> | null;
  created_at: string;
  resolved_at: string | null;
}

export interface PlanBlock {
  start: string;
  end: string;
  part?: string;
  title: string;
  block_type: string;
  task_id: number | null;
  reason: string;
}

export interface DailyPlan {
  date: string;
  blocks: PlanBlock[];
  unscheduled: { task_id: number; title: string; unplaced_minutes: number }[];
  notes: string[];
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
  result: {
    ok?: boolean;
    error?: string;
    [key: string]: unknown;
  };
}

export interface ChatResponse {
  conversation_id: number;
  reply: string;
  tool_calls: ToolCall[];
  approval: { approval_id: number; message: string; tool: string } | null;
  intent: string;
  mode: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant" | "tool";
  content: string;
  tool_name: string | null;
  tool_payload: unknown;
  created_at: string;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface DashboardData {
  total_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
  overdue_tasks: number;
  today_event_count: number;
  completion_by_day: { date: string; completed: number }[];
  priority_breakdown: Record<string, number>;
  upcoming_deadlines: { id: number; title: string; deadline: string; priority: string }[];
  today_events: { id: number; title: string; start: string; end: string; event_type: string }[];
  recent_activities: { id: number; action: string; actor: string; detail: string | null; at: string }[];
  overdue_list: { id: number; title: string; deadline: string; priority: string }[];
}

export interface AnalyticsData {
  weekly_completion: { week: string; completed: number; created: number }[];
  priority_breakdown: Record<string, number>;
  category_breakdown: { category: string; count: number }[];
  productivity_trend: { date: string; count: number }[];
}

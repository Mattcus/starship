// Shared API client, record types and formatting helpers.

export type Request = <T>(path: string, init?: RequestInit) => Promise<T>;

export class SignInRequired extends Error {}
/** STARSHIP itself can't be reached: the Mac is off or asleep, it isn't running, or the network is down. */
export class Unreachable extends Error {}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch('/api' + path, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(init.headers || {}) },
      credentials: 'same-origin',
    });
  } catch {
    throw new Unreachable("Can't reach Starship.");
  }
  // Tailscale answers for the Mac with a gateway error when STARSHIP isn't running behind it.
  if ([502, 503, 504].includes(response.status)) throw new Unreachable("Can't reach Starship.");
  if (!response.ok) {
    if (response.status === 401) throw new SignInRequired('Please sign in to continue.');
    const body = await response.json().catch(() => ({}));
    const detail = body.detail;
    const message = Array.isArray(detail) ? detail.map((item: { msg: string }) => item.msg).join(', ') : detail;
    throw new Error(message || 'Something went wrong. Please try again.');
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export const post = <T>(path: string, body?: unknown) => api<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });
export const patch = <T>(path: string, body: unknown) => api<T>(path, { method: 'PATCH', body: JSON.stringify(body) });
export const del = (path: string) => api<void>(path, { method: 'DELETE' });

export type Project = {
  id: number; title: string; description: string; type: string; work_type: string; category: string; status: string;
  progress: number; deadline: string | null; deadline_status: string; scope_status: string; cadence: string;
  priority: string; tags: string; notes: string; goal_id: number | null; updated_at?: string;
  focus_from?: string | null; focus_until?: string | null; focus_all_in?: boolean; expected_income_cents?: number | null; expected_income_on?: string | null; income_repeats_monthly?: boolean;
  parent_id?: number | null; quest_type?: 'main' | 'side'; quest_active?: boolean; is_day_job?: boolean; pinned_task_id?: number | null; target_cents?: number | null; target_period?: 'total' | 'monthly';
};
/** The next mission for a quest: the objective shown on Today and on the quest's page. */
export type Objective = { mission_id: number; title: string; detail: string; quest_id: number; quest_title: string; kind: string; status: string; pinned: boolean; next_step: string | null; due_date: string | null };
export type QuestRow = Project & {
  active_here: boolean; path: { id: number; title: string }[]; sub_quests: number[]; missions_open: number; missions_total_inside: number; missions_done_inside: number;
  progress_inside: number; objective: Objective | null; earned_cents: number | null;
};
export type Board = { has_active: boolean; hero: Objective | null; quests: { quest_id: number; title: string; quest_type: string; priority: string; objective: Objective | null }[] };
export type Step = { id: number; task_id: number; title: string; done: boolean; position: number };
export type Task = { id: number; project_id: number; title: string; section: string; description: string; status: string; estimate_minutes: number | null; due_date: string | null;
  kind?: string; start_time?: string; logged_minutes?: number; source?: string };
export type Crew = {
  id: number; name: string; role: string; personality: string; description: string; avatar: string; color: string; backend: string;
  model_name: string; active: boolean; check_in_style: string; check_in_frequency: string; quiet_hours: string; permissions: string;
};
export type Goal = {
  id: number; title: string; area: string; why: string; target_date: string | null; metric_label: string;
  target_value: number | null; current_value: number | null; tracks: string; status: string; progress_percent: number | null;
  projects: { id: number; title: string; status: string; progress: number }[];
};
export type Commitment = { id: number; title: string; for_date: string; status: string; crew_member_id: number | null; project_id: number | null; task_id: number | null; note: string };
export type Nudge = { id: number; title: string; message: string; kind: string; status: string; created_at: string; snoozed_until: string | null; source_key: string | null; crew_member_id: number | null };
export type ChatMessage = {
  id: number; role: string; content: string; provider: string; model_name: string; approval_action: string; approval_status: string;
  kind: string; created_at: string; speaker?: string;
};
export type Conversation = { key: string; title: string; member: Crew | null; unread: number; last_message: string; last_at: string | null };
export type Counts = { inbox_unread: number; chat_unread: number; approvals_pending: number };
export type Money = {
  months: { month: string; received_cents: number }[]; this_month_cents: number; three_month_average_cents: number;
  target_cents: number | null; target_progress_percent: number | null; monthly_expenses_cents: number | null;
  outstanding_cents: number; overdue_cents: number; outstanding_count: number;
  top_projects: { project_id: number; title: string; received_cents: number }[];
};
export type StepItem = { kind: string; title: string; detail: string; date?: string | null; project_id?: number };
export type Steps = {
  calendar_fresh: boolean; calendar_connected: boolean; calendar_last_sync: string | null; available_work_minutes_today: number | null;
  immediate_next: StepItem | null; work_suggestion: StepItem | null; items: StepItem[];
  finish_lines: { project_id: number; title: string; missing: string[]; complete: boolean }[]; empty_state: boolean;
};
export type CrewNote = { speaker: string; role?: string; message: string };
export type TodayData = {
  date: string; steps: Steps;
  briefing: { summary: string; crew_notes: CrewNote[]; notes_pending: boolean };
  commitments: Commitment[]; goals: Goal[];
  projects: { id: number; title: string; status: string; priority: string; progress: number; deadline: string | null; open_tasks: number; goal: string | null; next_task: { id: number; title: string; status: string } | null }[];
  crew_activity: { id: number; kind: string; title: string; message: string; member_id: number | null; member: string | null; status: string; created_at: string }[];
  money: Money; counts: Counts;
};
export type Invoice = { id: number; project_id: number; project_title: string; title: string; amount_cents: number; currency: string; issued_on: string | null; due_on: string | null; status: string; note: string; overdue_days: number };
export type Block = { id: number; title: string; start_at: string; end_at: string; project_id: number | null; task_id: number | null; reason: string; status: string; created_by: string; plan_batch: string };

// ---- Formatting ----
export const asDate = (value: string) => new Date(/[zZ]|[+-]\d{2}:\d{2}$/.test(value) || value.length <= 10 ? value : `${value}Z`);
export const localISODate = (date = new Date()) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
export const money = (cents: number, digits = 0) =>
  new Intl.NumberFormat(undefined, { style: 'currency', currency: 'AUD', currencyDisplay: 'narrowSymbol', maximumFractionDigits: digits, minimumFractionDigits: digits }).format(cents / 100);
export const shortDate = (value: string | null | undefined) =>
  value ? new Date(`${value.slice(0, 10)}T12:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';
export const dayLabel = (value: string) => {
  const date = new Date(`${value.slice(0, 10)}T12:00:00`);
  const today = new Date(); today.setHours(12, 0, 0, 0);
  const days = Math.round((date.getTime() - today.getTime()) / 86400000);
  if (days === 0) return 'Today';
  if (days === 1) return 'Tomorrow';
  if (days === -1) return 'Yesterday';
  if (days < 0) return `${-days} days ago`;
  if (days < 7) return date.toLocaleDateString(undefined, { weekday: 'long' });
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
};
export const timeAgo = (value: string) => {
  const minutes = Math.round((Date.now() - asDate(value).getTime()) / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)}h ago`;
  return asDate(value).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
};
export const clockTime = (value: string) => asDate(value).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
export const priorityLabel = (priority: string) => priority === 'main' ? 'main focus' : priority;
export const pretty = (value: string) => value.replaceAll('_', ' ');

// Crew members get a stable identity colour; members can override it in Settings.
export const CREW_COLORS = ['#FF8A24', '#F4C92E', '#8FB3B2', '#ACA0C3', '#9DB39E', '#8DB4D9', '#F0907F', '#F3F0E9'];
const DEFAULT_COLORS: Record<string, string> = { eleanor: '#FF8A24', clara: '#F4C92E', maya: '#8FB3B2' };
export const colorFor = (name: string | null | undefined, crew: Crew[] = []) => {
  if (!name) return '#F3F0E9';
  const member = crew.find(item => item.name.toLowerCase() === name.toLowerCase());
  if (member?.color) return member.color;
  return DEFAULT_COLORS[name.toLowerCase()] || CREW_COLORS[(name.length + name.charCodeAt(0)) % CREW_COLORS.length];
};

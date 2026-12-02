export type Person = { id: string; display_name: string; aliases?: string[]; role?: string };
export type Project = { id: string; name: string };
export type Workspace = { id: string; name: string; timezone: string; automation_policy: 'observe' | 'balanced' | 'proactive' };
export type Session = { workspace: Workspace; project: Project; person: Person; synthetic?: boolean; kind?: 'demo' | 'public_trial' | 'operator' | 'showcase' };
// Seeded sample workspace (older API responses without kind fall back to the synthetic flag).
export const isDemoSession = (session?: Session | null) => !!session && (session.kind ? session.kind === 'demo' : !!session.synthetic);
export type Invite = { code: string | null; expires_at: string | null; can_rotate: boolean };
export const inviteErrors: Record<string, string> = { INVITE_INVALID: 'Mã mời không đúng hoặc đã hết hạn.', NAME_TAKEN: 'Tên này đã có người dùng. Chọn tên khác hoặc nhập mã cá nhân.', WORKSPACE_FULL: 'Workspace đã đủ 30 người.', PERSONAL_CODE_INVALID: 'Mã cá nhân không đúng.', RATE_LIMIT: 'Bạn thao tác quá nhanh. Đợi một phút rồi thử lại.' };
export type Task = { id: string; workspace_id: string; project_id: string; title: string; description: string; owner_id: string | null; owner_name: string | null; status: 'open' | 'in_progress' | 'blocked' | 'done' | 'cancelled'; due_date: string | null; due_precision: 'date' | 'unknown'; version: number; sync_state: string; created_at: string; updated_at: string; manual_locks: string[]; deadline_changes?: number; evidence_count?: number; blocking_task_ids?: string[]; drift_risk?: 'high' | 'medium' | 'none'; drift_reasons?: string[] };
export type Evidence = { id: string; source_event_id: string; quote: string; char_start: number; char_end: number; provider: string; occurred_at: string; source_url: string | null; unavailable: boolean };
export type TaskEvent = { id: string; operation: string; prior_version: number; new_version: number; patch: Record<string, unknown>; before: Record<string, unknown>; actor: string; created_at: string; evidence_ids: string[] };
export type TaskDetail = Task & { evidence: Evidence[]; history: TaskEvent[]; dependencies: { id?: string; from_task?: string; to_task?: string; from_task_id?: string; to_task_id?: string; state?: string }[]; external_links?: { provider: string; external_url: string; last_synced_version: number }[] };
export type WorkspaceTemplate = 'general' | 'sprint_tech' | 'student_project' | 'ops_handover';
export type Proposal = { id: string; project_id?: string; operation: string; target_id: string | null; expected_version: number | null; patch: Record<string, unknown>; evidence: Evidence[]; reason_codes: string[]; status: string; title: string; uncertainties: string[]; clarification_options?: { due_date_options?: { label: string; due_date: string }[]; owner_candidates?: { id: string; display_name: string }[] }; created_at: string };
export type CoordinationTask = { id: string; title: string; owner_id: string | null; owner_name: string | null; due_date: string | null; status: string; version: number; deadline_changes: number; waiting_on_task_ids: string[]; evidence_ids: string[] };
export type CoordinationDraft = { task_id: string; owner_id: string | null; owner_name: string | null; due_date: string | null; reasons: string[]; evidence_ids: string[]; draft: string; sent: boolean };
export type CoordinationData = { needs_owner: CoordinationTask[]; needs_due: CoordinationTask[]; overdue: CoordinationTask[]; blocked: CoordinationTask[]; drifting: CoordinationTask[]; review_queue: { target_id: string | null; proposal_ids: string[]; titles: string[]; conflicts: { field: string; alternatives: { value: unknown; proposal_ids: string[] }[] }[]; requires_review: boolean }[]; workload: { owner_id: string | null; owner_name: string | null; counts: { open: number; blocked: number; overdue: number } }[]; followup_drafts: CoordinationDraft[]; as_of_date: string; notice: string };
export type AnalyticsData = { total_tasks: number; by_status: Record<string, number>; completion_rate: number; evidence_grounded_tasks: number; evidence_coverage_rate: number; duplicates_avoided: number; drifting_tasks: number; proposals: { pending: number; accepted: number; rejected: number; approval_rate: number }; sources_total: number; sources_by_provider: Record<string, number>; jobs_succeeded: number; jobs_failed: number; weekly_activity: { week_start: string; created: number; completed: number; updates_merged: number }[]; notice: string };
export type Integration = { provider: string; status: string; capabilities: string[]; message: string };
export type Scenario = { id: string; title: string; description: string; steps: { text: string; actor_alias: string; source_type: 'manual' | 'meeting'; occurred_at: string; expected_operation: string }[] };
export type Job = { id: string; state: string; attempts: number; error: string | null; result: { proposal_ids: string[]; task_ids: string[]; ignored: number; model_status: string } | null };
export type Ready = { database: boolean; llm_configured: boolean; model_status: string; worker: string };
export type Decision = { id: string; statement: string; evidence: Evidence[]; created_at: string };
export type SourceItem = { id: string; project_id: string; provider: string; kind: string; actor_id: string | null; actor_name: string | null; occurred_at: string; received_at: string; timezone: string; text: string; fixture_mode: boolean; job: Job | null; evidence: { id: string; quote: string; char_start: number; char_end: number }[] };
export type Brief = { due_today: Task[]; overdue: Task[]; waiting: Task[]; needs_review: number; summary: string };
export class ApiError extends Error { constructor(public code: string, message: string, public status: number) { super(message); } }
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  try {
    const response = await fetch(`/api${path}`, { ...options, cache: 'no-store', credentials: 'same-origin', signal: options.signal || AbortSignal.timeout(path === '/v1/meetings/audio' || path === '/v1/capture/ocr' ? 105000 : path === '/v1/assistant/ask' ? 90000 : 55000) });
    const body = response.status === 204 ? null : await response.json().catch(() => null);
    if (!response.ok) throw new ApiError(body?.error?.code || 'REQUEST_FAILED', body?.error?.message || 'Chưa xử lý được yêu cầu. Vui lòng thử lại.', response.status);
    return body as T;
  } catch (error) { if (error instanceof ApiError) throw error; throw new ApiError('NETWORK_ERROR', 'Kết nối bị gián đoạn hoặc hết thời gian chờ. Nội dung chưa gửi vẫn ở đây.', 0); }
}
export const json = (value: unknown, method = 'POST'): RequestInit => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value) });
export const statusLabel: Record<string, string> = { open: 'Cần làm', in_progress: 'Đang làm', blocked: 'Đang chờ', done: 'Hoàn thành', cancelled: 'Đã hủy', pending: 'Chờ duyệt', running: 'Đang xử lý', succeeded: 'Đã xử lý', failed: 'Thất bại', retry: 'Chờ thử lại', not_connected: 'Chưa kết nối', synced: 'Đã đồng bộ', reconciliation: 'Cần đối soát', setup_required: 'Cần thiết lập', configured: 'Đã cấu hình', connected: 'Đã kết nối', degraded: 'Gián đoạn', paused: 'Tạm dừng', simulated: 'Mô phỏng', accepted: 'Đã duyệt', rejected: 'Đã bỏ qua' };
export const operationLabel: Record<string, string> = { CREATE: 'Tạo công việc', PATCH: 'Cập nhật', LINK_EVIDENCE: 'Gắn nguồn bổ sung', COMPLETE: 'Hoàn thành', REOPEN: 'Mở lại', CANCEL: 'Hủy công việc', PROPOSE_DEPENDENCY: 'Thêm phụ thuộc', ASK_CLARIFICATION: 'Cần làm rõ', NO_OP: 'Không thay đổi', UNDO: 'Hoàn tác', MANUAL_CREATE: 'Tạo thủ công', MANUAL_PATCH: 'Sửa thủ công' };
export const fieldLabel: Record<string, string> = { title: 'Tên công việc', description: 'Mô tả', owner_id: 'Người phụ trách', due_date: 'Hạn hoàn thành', status: 'Trạng thái', dependency: 'Phụ thuộc', blocked: 'Đang chờ' };
export const sourceLabel: Record<string, string> = { manual: 'Nhập thủ công', meeting: 'Biên bản họp', slack: 'Slack', trello: 'Trello', discord: 'Discord', telegram: 'Telegram', google_calendar: 'Google Calendar', demo: 'Nguồn giả lập' };
export function dateOnly(date: string | null) { if (!date) return 'Chưa có hạn'; const [year, month, day] = date.split('-'); return `${day}/${month}/${year}`; }
export function dateTime(value: string) { return new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(value)); }
export function todayDate() { return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()); }
export function avatarTone(name?: string | null): string {
  const s = (name || '').trim();
  if (!s) return 'neutral';
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return `tone-${h % 5}`;
}

// Real data adapter: reads the signed-in workspace's canonical tasks and their history
// through the existing read-only API. Slack/Discord/Telegram/Trello activity reaches this
// source automatically once connected, because every channel updates the same tasks.
import { api, type Evidence, type Person, type Task, type TaskDetail, type TaskEvent, type Session } from '@/lib/api';
import type { HrActivity, HrActivityKind, HrChannel, HrDataset, HrSource, HrStatus, HrTask } from './types';

const MAX_TASKS = 40;
const CONCURRENCY = 6;

const channelOf = (provider: string | undefined): HrChannel | null => {
  if (!provider) return null;
  if (provider === 'slack' || provider === 'discord' || provider === 'telegram' || provider === 'trello') return provider;
  if (provider === 'meeting') return 'meeting';
  return 'hub';
};

const statusOf = (task: Task): HrStatus => task.status === 'done' ? 'done' : task.status === 'cancelled' ? 'cancelled' : task.status === 'open' ? 'todo' : 'doing';

const shortDate = (value: unknown) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value.slice(8, 10)}/${value.slice(5, 7)}` : 'chưa rõ';

function describe(event: TaskEvent, task: TaskDetail, names: Map<string, string>): { kind: HrActivityKind; summary: string } {
  const patch = event.patch || {}; const before = event.before || {}; const title = `“${task.title}”`;
  switch (event.operation) {
    case 'CREATE': case 'MANUAL_CREATE': return { kind: 'created', summary: `Tạo việc ${title}` };
    case 'COMPLETE': return { kind: 'completed', summary: `Hoàn thành ${title}` };
    case 'REOPEN': return { kind: 'reopened', summary: `Mở lại ${title}` };
    case 'CANCEL': return { kind: 'cancelled', summary: `Hủy ${title}` };
    case 'UNDO': return { kind: 'undone', summary: `Hoàn tác thay đổi gần nhất của ${title}` };
    case 'LINK_EVIDENCE': return { kind: 'evidence', summary: `Nhắc lại hoặc bổ sung thông tin cho ${title}` };
    case 'ADD_DEPENDENCY': return { kind: 'dependency', summary: `Ghi chú ${title} phải chờ một việc khác` };
    case 'REMOVE_DEPENDENCY': return { kind: 'dependency', summary: `Bỏ ghi chú chờ việc khác của ${title}` };
  }
  if ('status' in patch) {
    const next = patch.status;
    if (next === 'done') return { kind: 'completed', summary: `Hoàn thành ${title}` };
    if (next === 'blocked') return { kind: 'waiting', summary: `${title} đang phải chờ` };
    if (next === 'in_progress') return { kind: 'started', summary: `Bắt đầu làm ${title}` };
    if (next === 'cancelled') return { kind: 'cancelled', summary: `Hủy ${title}` };
    if (next === 'open') return { kind: 'reopened', summary: `Đưa ${title} về chưa làm` };
  }
  if ('owner_id' in patch) {
    const owner = typeof patch.owner_id === 'string' ? names.get(patch.owner_id) : undefined;
    return { kind: 'assigned', summary: owner ? `Giao ${title} cho ${owner}` : `Đổi người phụ trách ${title}` };
  }
  if ('due_date' in patch) return { kind: 'due_changed', summary: `Đổi hạn ${title} từ ${shortDate(before.due_date)} sang ${shortDate(patch.due_date)}` };
  return { kind: 'edited', summary: `Cập nhật nội dung ${title}` };
}

/** Actor strings look like "manual:<personId>", "review:<personId>", "telegram:<personId>". */
function actorOf(actor: string, people: Set<string>): { personId: string | null; channel: HrChannel | null } {
  const [prefix, rest] = actor.includes(':') ? [actor.slice(0, actor.indexOf(':')), actor.slice(actor.indexOf(':') + 1)] : [actor, ''];
  const personId = people.has(rest) ? rest : null;
  return { personId, channel: channelOf(prefix === 'manual' || prefix === 'review' || prefix === 'automatic' ? undefined : prefix) };
}

async function pool<T, R>(items: T[], size: number, run: (item: T) => Promise<R>): Promise<R[]> {
  const results: R[] = new Array(items.length); let next = 0;
  await Promise.all(Array.from({ length: Math.min(size, items.length) }, async () => { while (next < items.length) { const index = next++; results[index] = await run(items[index]); } }));
  return results;
}

export const workspaceSource: HrSource = {
  id: 'workspace',
  label: 'Không gian hiện tại',
  description: 'Công việc và lịch sử thật của không gian đang đăng nhập',
  isSample: false,
  async load(signal) {
    const [session, { items: tasks }, { items: persons }] = await Promise.all([
      api<Session>('/v1/session', { signal }), api<{ items: Task[] }>('/v1/tasks', { signal }),
      api<{ items: Person[] }>('/v1/people', { signal }),
    ]);
    const names = new Map(persons.map(person => [person.id, person.display_name]));
    const ids = new Set(names.keys());
    const recent = [...tasks].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, MAX_TASKS);
    const details = await pool(recent, CONCURRENCY, task => api<TaskDetail>(`/v1/tasks/${task.id}`, { signal }));
    const activities: HrActivity[] = [];
    for (const detail of details) {
      const evidence = new Map<string, Evidence>(detail.evidence.map(item => [item.id, item]));
      for (const event of detail.history) {
        const actor = actorOf(event.actor, ids);
        const provider = event.evidence_ids.map(id => evidence.get(id)?.provider).find(Boolean);
        const { kind, summary } = describe(event, detail, names);
        activities.push({ id: event.id, at: event.created_at, personId: actor.personId, taskId: detail.id, kind, summary, channel: channelOf(provider) || actor.channel || 'hub' });
      }
    }
    const hrTasks: HrTask[] = tasks.map(task => ({ id: task.id, title: task.title, ownerId: task.owner_id, status: statusOf(task), waiting: task.status === 'blocked', dueDate: task.due_date, updatedAt: task.updated_at }));
    const truncated = tasks.length > MAX_TASKS;
    const dataset: HrDataset = {
      label: 'Không gian hiện tại', isSample: session.synthetic === true && session.kind !== 'public_trial',
      people: persons.map(person => ({ id: person.id, name: person.display_name, role: person.role === 'admin' ? 'Quản lý' : undefined })),
      tasks: hrTasks, activities,
      note: `${session.synthetic && session.kind !== 'public_trial' ? 'Dữ liệu giả lập từ workspace dùng thử, không phải hồ sơ nhân viên thật.' : 'Dữ liệu của không gian được cấp quyền, không phải đánh giá hiệu suất nhân sự.'} ${truncated ? `Dòng thời gian lấy lịch sử của ${MAX_TASKS} việc cập nhật gần nhất trong ${tasks.length} việc API trả về; số liệu chỉ tính trên danh sách API trả về.` : 'Chỉ đọc danh sách công việc API trả về, không thay đổi gì.'}`,
    };
    return dataset;
  },
};

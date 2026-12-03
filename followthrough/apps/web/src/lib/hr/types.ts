// HR dashboard view model. The page renders only these shapes, so a new data source
// (Slack, Discord, Trello, or the canonical workspace API) is added by writing one
// adapter that returns an HrDataset; the UI does not change.

export type HrStatus = 'todo' | 'doing' | 'done' | 'cancelled';

export type HrChannel = 'slack' | 'discord' | 'telegram' | 'trello' | 'meeting' | 'hub';

export type HrPerson = { id: string; name: string; role?: string };

export type HrTask = {
  id: string;
  title: string;
  ownerId: string | null;
  status: HrStatus;
  /** Still in progress but waiting on something or someone. */
  waiting: boolean;
  dueDate: string | null;
  updatedAt: string;
  project?: string;
};

export type HrActivityKind =
  | 'created' | 'assigned' | 'due_changed' | 'started' | 'waiting' | 'completed'
  | 'reopened' | 'cancelled' | 'edited' | 'evidence' | 'dependency' | 'undone';

export type HrActivity = {
  id: string;
  at: string;
  /** Person who did it; null when the system cannot say who. */
  personId: string | null;
  taskId: string;
  kind: HrActivityKind;
  /** Plain-language sentence for non-technical readers. */
  summary: string;
  channel: HrChannel;
};

export type HrDataset = {
  label: string;
  isSample: boolean;
  people: HrPerson[];
  tasks: HrTask[];
  activities: HrActivity[];
  /** Honest scope note shown under the dashboard (limits, truncation, sample label). */
  note?: string;
};

export interface HrSource {
  id: string;
  label: string;
  description: string;
  isSample: boolean;
  load(signal?: AbortSignal): Promise<HrDataset>;
}

export const statusText: Record<HrStatus, string> = { todo: 'Chưa làm', doing: 'Đang làm', done: 'Đã xong', cancelled: 'Đã hủy' };

export const channelText: Record<HrChannel, string> = { slack: 'Slack', discord: 'Discord', telegram: 'Telegram', trello: 'Trello', meeting: 'Cuộc họp', hub: 'FOLLOWTHROUGH' };

'use client';
import { useEffect, useState } from 'react';
import {
  api,
  avatarTone,
  dateOnly,
  statusLabel,
  type CoordinationData,
  type CoordinationTask,
  type Task,
} from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';
import { TaskInlinePreview } from './task-inline-preview';

const reasonText: Record<string, string> = {
  NEEDS_OWNER: 'Thiếu người nhận',
  NEEDS_DUE: 'Thiếu hạn',
  OVERDUE: 'Quá hạn',
  BLOCKED: 'Đang bị chặn',
  DEADLINE_DRIFT: 'Dời hạn >=2 lần',
};

const reasonTone: Record<string, string> = {
  OVERDUE: 'coral',
  DEADLINE_DRIFT: 'coral',
  BLOCKED: 'amber',
  NEEDS_OWNER: 'amber',
  NEEDS_DUE: 'amber',
};

export function CoordinationPanel({ onOpenTask }: { onOpenTask: (taskId: string) => void }) {
  const hub = useHub();
  const [data, setData] = useState<CoordinationData | null>(null);
  const [tab, setTab] = useState<'all' | 'drifting' | 'overdue' | 'blocked' | 'needs_owner'>('all');
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const projectId = hub.session?.project.id;

  useEffect(() => {
    if (!hub.session || !projectId) {
      setData(null);
      return;
    }
    let active = true;
    api<CoordinationData>(`/v1/projects/${projectId}/coordination`)
      .then(value => {
        if (active && value && Array.isArray(value.followup_drafts)) setData(value);
      })
      .catch(() => {
        if (active) setData(null);
      });
    return () => {
      active = false;
    };
  }, [hub.session?.workspace.id, projectId, hub.tasks.length, hub.proposals.length]);

  if (!data) return null;

  const totalRisks =
    data.drifting.length +
    data.overdue.length +
    data.blocked.length +
    data.needs_owner.length +
    data.needs_due.length;

  const coordTaskMap = new Map<string, CoordinationTask>();
  for (const group of [
    data.drifting,
    data.overdue,
    data.blocked,
    data.needs_owner,
    data.needs_due,
  ]) {
    for (const entry of group) {
      if (!coordTaskMap.has(entry.id)) coordTaskMap.set(entry.id, entry);
    }
  }

  const filteredDrafts = data.followup_drafts.filter(draft => {
    if (tab === 'all') return true;
    if (tab === 'drifting') return draft.reasons.includes('DEADLINE_DRIFT');
    if (tab === 'overdue') return draft.reasons.includes('OVERDUE');
    if (tab === 'blocked') return draft.reasons.includes('BLOCKED');
    if (tab === 'needs_owner') return draft.reasons.includes('NEEDS_OWNER');
    return true;
  });

  const copyDraft = async (text: string) => {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('CLIPBOARD_UNAVAILABLE');
      await navigator.clipboard.writeText(text);
      hub.notify('Đã sao chép bản nháp nhắc việc (chưa tự gửi).');
    } catch {
      hub.notify('Trình duyệt chưa cấp quyền clipboard; bạn có thể bôi đen sao chép trực tiếp.');
    }
  };

  const toggleExpand = (taskId: string) => {
    setExpandedIds(prev => ({ ...prev, [taskId]: !prev[taskId] }));
  };

  return (
    <section className="coordination-panel panel" aria-label="Điều phối rủi ro và nhắc việc">
      <div className="section-title">
        <h2>Rủi ro thực thi &amp; Bản nháp nhắc việc</h2>
        <span className={`tag ${totalRisks > 0 ? 'amber' : 'mint'}`}>
          {totalRisks > 0 ? `${totalRisks} điểm cần chú ý` : 'Chưa ghi nhận rủi ro'}
        </span>
      </div>
      <div className="coord-chips" role="tablist" aria-label="Lọc rủi ro điều phối">
        {[
          ['all', `Tất cả nháp (${data.followup_drafts.length})`],
          ['drifting', `Trôi hạn (${data.drifting.length})`],
          ['overdue', `Quá hạn (${data.overdue.length})`],
          ['blocked', `Bị chặn (${data.blocked.length})`],
          ['needs_owner', `Thiếu chủ (${data.needs_owner.length})`],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`coord-chip ${tab === key ? 'active' : ''}`}
            onClick={() => setTab(key as typeof tab)}
          >
            {label}
          </button>
        ))}
      </div>

      {data.review_queue.some(item => item.conflicts.length > 0) && (
        <div className="info-note" role="status">
          <strong>
            Có {data.review_queue.filter(i => i.conflicts.length > 0).length} đề xuất xung đột
            trường dữ liệu
          </strong>{' '}
          chờ đối chiếu trong Inbox AI.
        </div>
      )}

      {filteredDrafts.length > 0 ? (
        <div className="draft-list">
          {filteredDrafts.slice(0, 4).map(item => {
            const hubTask = hub.tasks.find(t => t.id === item.task_id) || null;
            const metaTask = coordTaskMap.get(item.task_id) || null;
            const linkedTask: Task | null =
              hubTask ||
              (metaTask
                ? {
                    id: item.task_id,
                    workspace_id: hub.session?.workspace.id || '',
                    project_id: hub.session?.project.id || '',
                    title: metaTask.title,
                    description: '',
                    owner_id: metaTask.owner_id,
                    owner_name: metaTask.owner_name,
                    status: (metaTask.status as Task['status']) || 'open',
                    due_date: metaTask.due_date,
                    due_precision: metaTask.due_date ? 'date' : 'unknown',
                    version: metaTask.version || 1,
                    sync_state: 'not_connected',
                    created_at: new Date().toISOString(),
                    updated_at: new Date().toISOString(),
                    manual_locks: [],
                    deadline_changes: metaTask.deadline_changes,
                    evidence_count: metaTask.evidence_ids.length,
                    blocking_task_ids: metaTask.waiting_on_task_ids,
                  }
                : null);

            const status = linkedTask?.status || 'open';
            const taskTitle = linkedTask?.title || `Công việc #${item.task_id.slice(0, 8)}`;
            const ownerName = linkedTask?.owner_name ?? item.owner_name;
            const dueDate = linkedTask?.due_date ?? item.due_date;
            const projectName = linkedTask
              ? hub.projects.find(p => p.id === linkedTask.project_id)?.name
              : undefined;
            const evidenceCount = linkedTask?.evidence_count ?? item.evidence_ids.length;
            const version = linkedTask?.version ?? 1;
            const isExpanded = !!expandedIds[item.task_id];

            return (
              <article
                className={`draft-card status-${status} ${isExpanded ? 'is-expanded' : ''}`}
                key={item.task_id}
                onClick={() => onOpenTask(item.task_id)}
              >
                <div className="draft-head">
                  <div className="draft-tags">
                    <span className="task-id-chip">#{item.task_id.slice(0, 8)}</span>
                    {projectName && (
                      <span className="task-project-chip" title={projectName}>
                        <Icon name="projects" size={11} />
                        {projectName}
                      </span>
                    )}
                    <span className={`status-tiny ${status}`}>{statusLabel[status] || status}</span>
                    {item.reasons.map(r => (
                      <span className={`tag ${reasonTone[r] || 'amber'}`} key={r}>
                        {reasonText[r] || r}
                      </span>
                    ))}
                  </div>
                  <span className="tag neutral">BẢN NHÁP · CHƯA GỬI</span>
                </div>

                <h3>
                  <button
                    type="button"
                    className="task-card-title-btn"
                    onClick={event => {
                      event.stopPropagation();
                      onOpenTask(item.task_id);
                    }}
                  >
                    {taskTitle}
                  </button>
                </h3>

                {!isExpanded && linkedTask?.description && (
                  <p className="task-card-desc">{linkedTask.description}</p>
                )}

                <div className="task-card-meta">
                  <span className="task-owner">
                    <span
                      className={`avatar ${ownerName ? avatarTone(ownerName) : 'neutral'}`}
                    >
                      {ownerName?.charAt(0) || '?'}
                    </span>
                    {ownerName || 'Chưa gán'}
                  </span>
                  <span className={`task-due ${!dueDate ? 'unknown' : ''}`}>
                    <Icon name="clock" size={13} />
                    {dateOnly(dueDate)}
                  </span>
                  <span className="draft-card-version">
                    <Icon name="source" size={12} />
                    {evidenceCount ? `${evidenceCount} nguồn · ` : ''}v{version}
                  </span>
                </div>

                <div className="draft-quote-box">
                  <p className="draft-body">{item.draft}</p>
                </div>

                <div
                  className="draft-card-footer"
                  onClick={event => event.stopPropagation()}
                >
                  <div>
                    {linkedTask && (
                      <button
                        type="button"
                        className={`card-expand-btn ${isExpanded ? 'open' : ''}`}
                        aria-expanded={isExpanded}
                        onClick={() => toggleExpand(item.task_id)}
                      >
                        <span>{isExpanded ? 'Thu gọn' : 'Xem nhanh'}</span>
                        <Icon name="chevron" size={13} />
                      </button>
                    )}
                  </div>
                  <div className="draft-actions">
                    <button
                      type="button"
                      className="button secondary small"
                      onClick={() => {
                        void copyDraft(item.draft);
                      }}
                    >
                      <Icon name="source" size={13} />
                      Sao chép nháp
                    </button>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => onOpenTask(item.task_id)}
                    >
                      Mở việc <Icon name="arrow" size={12} />
                    </button>
                  </div>
                </div>

                {isExpanded && linkedTask && (
                  <TaskInlinePreview task={linkedTask} openDetail={onOpenTask} />
                )}
              </article>
            );
          })}
        </div>
      ) : (
        <div className="empty-small">Chưa có bản nháp nhắc việc nào thuộc nhóm đã lọc.</div>
      )}
      <p className="small-text muted coord-notice">{data.notice}</p>
    </section>
  );
}

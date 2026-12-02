'use client';
import { useState, type MouseEvent } from 'react';
import { api, avatarTone, dateOnly, json, statusLabel, type Task } from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';
import { TaskInlinePreview } from './task-inline-preview';

export function TaskCard({
  task,
  open,
  compact = false,
}: {
  task: Task;
  open: (id: string) => void;
  compact?: boolean;
}) {
  const hub = useHub();
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);

  const projectName = hub.projects.find(project => project.id === task.project_id)?.name;

  const toggleDone = async (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (busy) return;
    const nextStatus = task.status === 'done' ? 'open' : 'done';
    setBusy(true);
    try {
      await api(
        `/v1/tasks/${task.id}`,
        json({ expected_version: task.version, patch: { status: nextStatus } }, 'PATCH'),
      );
      await hub.refresh();
      hub.notify(
        nextStatus === 'done'
          ? `Đã hoàn thành "${task.title}".`
          : `Đã mở lại "${task.title}".`,
      );
    } catch (err) {
      hub.notify((err as Error).message || 'Không cập nhật được trạng thái công việc.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <article
      className={`task-card status-${task.status} ${compact ? 'compact' : ''} ${task.status === 'done' ? 'is-done' : ''} ${expanded ? 'is-expanded' : ''}`}
      data-task-id={task.id}
      onClick={() => open(task.id)}
    >
      <div className="task-card-top">
        <button
          type="button"
          className={`task-checkbox ${task.status === 'done' ? 'checked' : ''}`}
          aria-label={task.status === 'done' ? 'Mở lại công việc' : 'Hoàn thành nhanh'}
          title={task.status === 'done' ? 'Mở lại công việc' : 'Hoàn thành nhanh'}
          disabled={busy}
          onClick={event => {
            void toggleDone(event);
          }}
        >
          {task.status === 'done' && <Icon name="check" size={11} />}
        </button>
        <span className="task-id-chip">#{task.id.slice(0, 8)}</span>
        {projectName && (
          <span className="task-project-chip" title={projectName}>
            <Icon name="projects" size={11} />
            {projectName}
          </span>
        )}
        {task.drift_risk && task.drift_risk !== 'none' && (
          <span
            className={`drift-badge ${task.drift_risk}`}
            title={(task.drift_reasons || []).join(' · ')}
          >
            {task.drift_reasons?.[0] || 'Nguy cơ trôi việc'}
          </span>
        )}
      </div>

      <h3>
        <button
          type="button"
          className="task-card-title-btn"
          onClick={event => {
            event.stopPropagation();
            open(task.id);
          }}
        >
          {task.title}
        </button>
      </h3>

      {!expanded && task.description && <p className="task-card-desc">{task.description}</p>}

      {!expanded && (task.blocking_task_ids?.length || 0) > 0 && (
        <div className="task-blocker-hint">
          <Icon name="clock" size={12} />
          Đang chờ {task.blocking_task_ids!.length} việc tiền đề
        </div>
      )}

      <div className="task-card-meta">
        <span className="task-owner">
          <span className={`avatar ${task.owner_id ? avatarTone(task.owner_name) : 'neutral'}`}>
            {task.owner_name?.charAt(0) || '?'}
          </span>
          {task.owner_name || 'Chưa giao'}
        </span>
        <span className={`task-due ${!task.due_date ? 'unknown' : ''}`}>
          <Icon name="clock" size={13} />
          {task.due_date ? dateOnly(task.due_date) : 'Chưa có hạn'}
        </span>
      </div>

      <div className="task-card-bottom">
        <span>
          <Icon name="source" size={12} />
          {task.evidence_count ? `${task.evidence_count} nguồn · ` : ''}v{task.version}
        </span>
        <div className="task-card-bottom-right" onClick={event => event.stopPropagation()}>
          <span className={`status-tiny ${task.status}`}>{statusLabel[task.status]}</span>
          <button
            type="button"
            className={`card-expand-btn ${expanded ? 'open' : ''}`}
            aria-expanded={expanded}
            onClick={() => setExpanded(prev => !prev)}
          >
            <span>{expanded ? 'Thu gọn' : 'Xem nhanh'}</span>
            <Icon name="chevron" size={13} />
          </button>
        </div>
      </div>

      {expanded && <TaskInlinePreview task={task} openDetail={open} />}
    </article>
  );
}

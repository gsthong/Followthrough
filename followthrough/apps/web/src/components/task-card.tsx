'use client';
import { avatarTone, dateOnly, statusLabel, type Task } from '@/lib/api';
import { Icon } from './icons';

export function TaskCard({
  task,
  open,
  compact = false,
}: {
  task: Task;
  open: (id: string) => void;
  compact?: boolean;
}) {
  return (
    <button
      type="button"
      className={`task-card status-${task.status} ${compact ? 'compact' : ''} ${task.status === 'done' ? 'is-done' : ''}`}
      onClick={() => open(task.id)}
      data-task-id={task.id}
    >
      <div className="task-card-top">
        <span className={`task-checkbox ${task.status === 'done' ? 'checked' : ''}`}>
          {task.status === 'done' && <Icon name="check" size={11} />}
        </span>
        <span className="task-id-chip">#{task.id.slice(0, 8)}</span>
        {task.drift_risk && task.drift_risk !== 'none' && (
          <span
            className={`drift-badge ${task.drift_risk}`}
            title={(task.drift_reasons || []).join(' · ')}
          >
            {task.drift_reasons?.[0] || 'Nguy cơ trôi việc'}
          </span>
        )}
      </div>

      <h3>{task.title}</h3>
      {!compact && task.description && <p>{task.description}</p>}

      <div className="task-card-meta">
        <span className="task-owner">
          <span className={`avatar ${task.owner_id ? avatarTone(task.owner_name) : 'neutral'}`}>
            {task.owner_name?.charAt(0) || '?'}
          </span>
          {task.owner_name || 'Chưa giao'}
        </span>
        <span className={`task-due ${!task.due_date ? 'unknown' : ''}`}>
          <Icon name="clock" size={13} />
          {task.due_date ? dateOnly(task.due_date).slice(0, 5) : 'Chưa có hạn'}
        </span>
      </div>

      <div className="task-card-bottom">
        <span>
          <Icon name="source" size={12} />
          {task.evidence_count ? `${task.evidence_count} nguồn · ` : ''}v{task.version}
        </span>
        <span className={`status-tiny ${task.status}`}>{statusLabel[task.status]}</span>
      </div>
    </button>
  );
}

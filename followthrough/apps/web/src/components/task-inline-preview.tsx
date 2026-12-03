'use client';
import { useCallback, useEffect, useState } from 'react';
import {
  api,
  json,
  dateOnly,
  dateTime,
  operationLabel,
  sourceLabel,
  statusLabel,
  type Task,
  type TaskDetail,
} from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';

const QUICK_STATUSES = ['open', 'in_progress', 'blocked', 'done'] as const;

export function TaskInlinePreview({
  task,
  openDetail,
}: {
  task: Task;
  openDetail: (id: string) => void;
}) {
  const hub = useHub();
  const [detail, setDetail] = useState<TaskDetail | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const loadDetail = useCallback(async () => {
    setError('');
    try {
      const value = await api<TaskDetail>(`/v1/tasks/${task.id}`);
      setDetail(value);
    } catch (err) {
      setError((err as Error).message || 'Không tải được chi tiết công việc.');
    }
  }, [task.id]);

  useEffect(() => {
    let active = true;
    setError('');
    api<TaskDetail>(`/v1/tasks/${task.id}`)
      .then(value => {
        if (active) setDetail(value);
      })
      .catch(err => {
        if (active) setError((err as Error).message || 'Không tải được chi tiết công việc.');
      });
    return () => {
      active = false;
    };
  }, [task.id, task.version]);

  const quickStatus = async (nextStatus: string) => {
    if (busy || task.status === nextStatus) return;
    setBusy(true);
    setError('');
    try {
      await api(
        `/v1/tasks/${task.id}`,
        json({ expected_version: task.version, patch: { status: nextStatus } }, 'PATCH'),
      );
      await loadDetail();
      await hub.refresh();
      hub.notify(`Đã chuyển trạng thái sang ${statusLabel[nextStatus] || nextStatus}.`);
    } catch (err) {
      setError((err as Error).message || 'Không cập nhật được trạng thái.');
    } finally {
      setBusy(false);
    }
  };

  const projectName =
    hub.projects.find(project => project.id === task.project_id)?.name || 'Mặc định';
  const fullDescription = detail?.description ?? task.description;
  const blockerIds = Array.from(
    new Set([
      ...(task.blocking_task_ids || []),
      ...((detail?.dependencies || [])
        .map(dep => dep.to_task_id || dep.to_task)
        .filter((id): id is string => Boolean(id && id !== task.id))),
    ]),
  );
  const latestEvent =
    detail && detail.history.length > 0
      ? [...detail.history].sort((a, b) => b.new_version - a.new_version)[0]
      : null;

  return (
    <div className="task-card-inline" onClick={event => event.stopPropagation()}>
      <div className="inline-status-row">
        <span className="inline-label">Đổi trạng thái nhanh:</span>
        <div className="inline-status-pills">
          {QUICK_STATUSES.map(st => {
            const active = task.status === st;
            return (
              <button
                key={st}
                type="button"
                className={`inline-status-pill ${active ? `active-${st}` : ''}`}
                aria-pressed={active}
                disabled={busy}
                onClick={() => {
                  void quickStatus(st);
                }}
              >
                {statusLabel[st] || st}
              </button>
            );
          })}
        </div>
      </div>

      {fullDescription && <p className="inline-full-desc">{fullDescription}</p>}

      <dl className="inline-meta-grid">
        <div>
          <dt>Dự án</dt>
          <dd>{projectName}</dd>
        </div>
        <div>
          <dt>Hạn hoàn thành</dt>
          <dd>
            {dateOnly(task.due_date)}
            {(task.deadline_changes || 0) > 0 ? ` (dời ${task.deadline_changes} lần)` : ''}
          </dd>
        </div>
        <div>
          <dt>Cập nhật</dt>
          <dd>{dateTime(task.updated_at)}</dd>
        </div>
        <div>
          <dt>Đồng bộ</dt>
          <dd>{statusLabel[task.sync_state] || task.sync_state}</dd>
        </div>
      </dl>

      {blockerIds.length > 0 && (
        <div className="inline-blockers">
          <span className="inline-label">Việc cần xong trước:</span>
          <div className="inline-blocker-list">
            {blockerIds.map(blockerId => {
              const blocker = hub.tasks.find(item => item.id === blockerId);
              return (
                <button
                  key={blockerId}
                  type="button"
                  className="inline-blocker-chip"
                  onClick={() => openDetail(blockerId)}
                >
                  <Icon name="clock" size={12} />
                  <span>{blocker ? blocker.title : `#${blockerId.slice(0, 8)}`}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="inline-evidence-block">
        {!detail && !error ? (
          <div className="inline-loading">
            <span className="spinner" />
            Đang tải trích dẫn &amp; lịch sử…
          </div>
        ) : error ? (
          <div className="inline-error" role="alert">
            <span>{error}</span>
            <button
              type="button"
              className="link-button"
              onClick={() => {
                void loadDetail();
              }}
            >
              Thử lại
            </button>
          </div>
        ) : detail && detail.evidence.length > 0 ? (
          <div className="inline-evidence-list">
            {detail.evidence.slice(0, 2).map(ev => (
              <div className="inline-evidence-item" key={ev.id}>
                <div className="inline-evidence-head">
                  <span>
                    <Icon name="source" size={12} />
                    {sourceLabel[ev.provider] || 'Nguồn đã ghi nhận'}
                  </span>
                  <small>{dateTime(ev.occurred_at)}</small>
                </div>
                <blockquote>
                  {ev.unavailable ? 'Nguồn đã được gỡ hoặc không còn quyền xem.' : ev.quote}
                </blockquote>
                <small className="inline-evidence-range">
                  [{ev.char_start}..{ev.char_end}]
                </small>
              </div>
            ))}
            {detail.evidence.length > 2 && (
              <small className="muted">
                +{detail.evidence.length - 2} nguồn khác trong chi tiết
              </small>
            )}
          </div>
        ) : (
          <small className="muted">
            Chưa có trích dẫn tự động (công việc tạo thủ công hoặc dữ liệu mẫu).
          </small>
        )}

        {latestEvent && (
          <div className="inline-history-line">
            Gần nhất: {operationLabel[latestEvent.operation] || latestEvent.operation} · v
            {latestEvent.new_version} · {dateTime(latestEvent.created_at)}
          </div>
        )}
      </div>

      <div className="inline-footer">
        <button type="button" className="link-button" onClick={() => openDetail(task.id)}>
          Mở ngăn chỉnh sửa &amp; toàn bộ lịch sử <Icon name="arrow" size={13} />
        </button>
      </div>
    </div>
  );
}

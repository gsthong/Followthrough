'use client';
import { useEffect, useRef, useState } from 'react';
import {
  api,
  json,
  dateOnly,
  dateTime,
  fieldLabel,
  operationLabel,
  sourceLabel,
  statusLabel,
  type TaskDetail as Detail,
  type Evidence,
} from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';

export function EvidenceCard({ evidence }: { evidence: Evidence }) {
  return (
    <article className="evidence-card">
      <div className="evidence-heading">
        <span>
          <Icon name="source" size={14} />
          {sourceLabel[evidence.provider] || 'Nguồn đã ghi nhận'}
        </span>
        <small>{dateTime(evidence.occurred_at)}</small>
      </div>
      {evidence.unavailable ? (
        <p>Nguồn đã được gỡ hoặc không còn quyền xem.</p>
      ) : (
        <blockquote>{evidence.quote}</blockquote>
      )}
      <small className="evidence-id">
        Mã nguồn {evidence.source_event_id.slice(0, 8)} · Ký tự [{evidence.char_start}..
        {evidence.char_end}] · Trích dẫn nguyên văn
      </small>
    </article>
  );
}

function safeExternalUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' &&
      !url.username &&
      !url.password &&
      ['trello.com', 'calendar.google.com', 'www.google.com'].includes(url.hostname)
      ? url.href
      : null;
  } catch {
    return null;
  }
}

export function TaskDetail({ id, close }: { id: string; close: () => void }) {
  const hub = useHub();
  const [task, setTask] = useState<Detail | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState('overview');
  const [editing, setEditing] = useState(false);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [owner, setOwner] = useState('');
  const [due, setDue] = useState('');
  const [status, setStatus] = useState('open');
  const dialog = useRef<HTMLDivElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);

  const load = async () => {
    const value = await api<Detail>(`/v1/tasks/${id}`);
    setTask(value);
    setTitle(value.title);
    setDescription(value.description);
    setOwner(value.owner_id || '');
    setDue(value.due_date || '');
    setStatus(value.status);
    setSelectedVersion(null);
  };

  useEffect(() => {
    let active = true;
    setError('');
    setSelectedVersion(null);
    api<Detail>(`/v1/tasks/${id}`)
      .then(value => {
        if (active) {
          setTask(value);
          setTitle(value.title);
          setDescription(value.description);
          setOwner(value.owner_id || '');
          setDue(value.due_date || '');
          setStatus(value.status);
        }
      })
      .catch(err => {
        if (active) setError(err.message);
      });
    previousFocus.current = document.activeElement as HTMLElement;
    dialog.current?.focus();
    const key = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close();
      if (event.key === 'Tab' && dialog.current) {
        const focusable = Array.from(
          dialog.current.querySelectorAll<HTMLElement>(
            'button:not(:disabled), a[href], input:not(:disabled), textarea:not(:disabled), select:not(:disabled)',
          ),
        );
        const first = focusable[0],
          last = focusable.at(-1);
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener('keydown', key);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      active = false;
      document.removeEventListener('keydown', key);
      document.body.style.overflow = overflow;
      previousFocus.current?.focus();
    };
  }, [id, close]);

  const historical = selectedVersion !== null && selectedVersion !== task?.version;

  const mutate = async (undo = false, complete = false) => {
    if (!task || historical) return;
    setBusy(true);
    setError('');
    try {
      const values = { title, description, owner_id: owner || null, due_date: due || null, status };
      const patch = complete
        ? { status: task.status === 'done' ? 'open' : 'done' }
        : Object.fromEntries(
            Object.entries(values).filter(([key, value]) => value !== task[key as keyof Detail]),
          );
      if (!undo && !Object.keys(patch).length) {
        setBusy(false);
        setEditing(false);
        return;
      }
      await api(
        `/v1/tasks/${id}${undo ? '/undo' : ''}`,
        json(
          undo ? { expected_version: task.version } : { expected_version: task.version, patch },
          undo ? 'POST' : 'PATCH',
        ),
      );
      await load();
      await hub.refresh();
      setEditing(false);
      hub.notify(
        undo ? 'Đã hoàn tác bằng thay đổi bù; lịch sử vẫn được giữ.' : 'Đã cập nhật công việc chính.',
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const quickStatus = async (nextStatus: string) => {
    if (!task || historical || task.status === nextStatus) return;
    setBusy(true);
    setError('');
    try {
      await api(
        `/v1/tasks/${id}`,
        json({ expected_version: task.version, patch: { status: nextStatus } }, 'PATCH'),
      );
      await load();
      await hub.refresh();
      hub.notify(`Đã chuyển trạng thái sang ${statusLabel[nextStatus] || nextStatus}.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const display = (key: string, value: unknown) =>
    value === null || value === undefined || value === ''
      ? 'Chưa xác định'
      : key === 'due_date'
        ? dateOnly(String(value))
        : key === 'owner_id'
          ? hub.people.find(person => person.id === value)?.display_name || 'Chưa xác định'
          : key === 'status'
            ? statusLabel[String(value)] || String(value)
            : String(value);

  const timelineAsc = task ? [...task.history].sort((a, b) => a.new_version - b.new_version) : [];
  const timeTravelSnapshot = (() => {
    if (!task || selectedVersion === null || selectedVersion === task.version) return null;
    const state: Record<string, unknown> = {
      title: '',
      description: '',
      owner_id: null,
      due_date: null,
      status: 'open',
    };
    let matchedEvent = timelineAsc[0] || null;
    for (const ev of timelineAsc) {
      if (ev.new_version > selectedVersion) break;
      Object.assign(state, ev.patch || {});
      matchedEvent = ev;
    }
    const matchedEvidence = matchedEvent
      ? task.evidence.filter(ev => matchedEvent.evidence_ids?.includes(ev.id))
      : [];
    return { version: selectedVersion, state, event: matchedEvent, evidence: matchedEvidence };
  })();

  return (
    <div
      className="drawer-overlay"
      onClick={event => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div
        className="task-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="task-detail-title"
        tabIndex={-1}
        ref={dialog}
      >
        <div className="drawer-top">
          <span>
            <Icon name="tasks" size={16} /> CHI TIẾT CÔNG VIỆC
          </span>
          <button type="button" className="icon-button" onClick={close} aria-label="Đóng chi tiết">
            <Icon name="close" />
          </button>
        </div>

        {error && (
          <div className="error-box" role="alert">
            {error}
            <button type="button" onClick={() => load().catch(err => setError(err.message))}>
              Tải lại trạng thái mới nhất
            </button>
          </div>
        )}

        {!task ? (
          !error && (
            <div className="loading">
              <span className="spinner" />
              Đang lấy nguồn và lịch sử…
            </div>
          )
        ) : (
          <>
            <div className="drawer-title">
              <span className={`status-badge ${task.status}`}>{statusLabel[task.status]}</span>
              <h2 id="task-detail-title">{task.title}</h2>
              <div className="task-canonical">
                Mã định danh: <code data-testid="canonical-id">{task.id}</code> · Phiên bản{' '}
                {task.version}
              </div>
              <div className="drawer-actions">
                <button
                  type="button"
                  className="button primary small"
                  disabled={busy || historical}
                  onClick={() => mutate(false, true)}
                >
                  <Icon name="check" size={15} />
                  {task.status === 'done' ? 'Mở lại' : 'Đánh dấu hoàn thành'}
                </button>
                {['open', 'blocked'].includes(task.status) && (
                  <button
                    type="button"
                    className="button secondary small"
                    disabled={busy || historical}
                    onClick={() => {
                      void quickStatus('in_progress');
                    }}
                  >
                    Bắt đầu làm
                  </button>
                )}
                <button
                  type="button"
                  className="button secondary small"
                  disabled={busy || historical}
                  onClick={() => setEditing(!editing)}
                >
                  Chỉnh sửa
                </button>
                <button
                  type="button"
                  className="button secondary small"
                  disabled={busy || historical || task.history.length === 0}
                  onClick={() => mutate(true)}
                >
                  <Icon name="undo" size={14} />
                  Hoàn tác
                </button>
              </div>
            </div>

            <div className="drawer-tabs">
              {[
                ['overview', 'Tổng quan'],
                ['evidence', `Nguồn (${task.evidence.length})`],
                ['history', `Lịch sử (${task.history.length})`],
              ].map(([value, name]) => (
                <button
                  type="button"
                  key={value}
                  className={tab === value ? 'active' : ''}
                  onClick={() => setTab(value)}
                >
                  {name}
                </button>
              ))}
            </div>

            {timelineAsc.length > 0 && (
              <div className="version-timetravel" aria-label="Xem lại lịch sử từng phiên bản">
                <span>Time-Travel:</span>
                {timelineAsc.map(ev => (
                  <button
                    key={ev.id}
                    type="button"
                    className={(selectedVersion ?? task.version) === ev.new_version ? 'active' : ''}
                    onClick={() =>
                      setSelectedVersion(ev.new_version === task.version ? null : ev.new_version)
                    }
                  >
                    v{ev.new_version}
                  </button>
                ))}
              </div>
            )}

            <div className="drawer-content">
              {timeTravelSnapshot && (
                <div className="timetravel-banner">
                  <div className="timetravel-head">
                    <strong>
                      Ảnh chụp tại phiên bản v{timeTravelSnapshot.version} · Chỉ xem, quay về bản
                      hiện tại để chỉnh sửa
                    </strong>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => setSelectedVersion(null)}
                    >
                      Quay về v{task.version}
                    </button>
                  </div>
                  <p>
                    {timeTravelSnapshot.event
                      ? `${operationLabel[timeTravelSnapshot.event.operation] || timeTravelSnapshot.event.operation} · ${dateTime(timeTravelSnapshot.event.created_at)}`
                      : ''}
                  </p>
                  <dl className="timetravel-props">
                    <div>
                      <dt>Tên</dt>
                      <dd>{String(timeTravelSnapshot.state.title || task.title)}</dd>
                    </div>
                    <div>
                      <dt>Phụ trách</dt>
                      <dd>{display('owner_id', timeTravelSnapshot.state.owner_id)}</dd>
                    </div>
                    <div>
                      <dt>Hạn</dt>
                      <dd>{display('due_date', timeTravelSnapshot.state.due_date)}</dd>
                    </div>
                    <div>
                      <dt>Trạng thái</dt>
                      <dd>{display('status', timeTravelSnapshot.state.status)}</dd>
                    </div>
                  </dl>
                  {timeTravelSnapshot.evidence.length > 0 && (
                    <div className="evidence-list">
                      {timeTravelSnapshot.evidence.map(ev => (
                        <EvidenceCard key={ev.id} evidence={ev} />
                      ))}
                    </div>
                  )}
                </div>
              )}

              {editing && !historical && (
                <form
                  className="edit-form"
                  onSubmit={event => {
                    event.preventDefault();
                    void mutate();
                  }}
                >
                  <h3>Chỉnh sửa thủ công</h3>
                  <p>Trường sửa thủ công sẽ được khóa với cập nhật tự động; mọi thay đổi giữ lịch sử.</p>
                  <label>
                    Tên công việc
                    <input
                      required
                      maxLength={300}
                      value={title}
                      disabled={busy || historical}
                      onChange={event => setTitle(event.target.value)}
                    />
                  </label>
                  <label>
                    Mô tả
                    <textarea
                      value={description}
                      disabled={busy || historical}
                      maxLength={5000}
                      onChange={event => setDescription(event.target.value)}
                    />
                  </label>
                  <div className="form-two">
                    <label>
                      Người phụ trách
                      <select
                        value={owner}
                        disabled={busy || historical}
                        onChange={event => setOwner(event.target.value)}
                      >
                        <option value="">Chưa xác định</option>
                        {hub.people.map(person => (
                          <option key={person.id} value={person.id}>
                            {person.display_name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Hạn hoàn thành
                      <input
                        type="date"
                        value={due}
                        disabled={busy || historical}
                        onChange={event => setDue(event.target.value)}
                      />
                    </label>
                  </div>
                  <label>
                    Trạng thái
                    <select
                      value={status}
                      disabled={busy || historical}
                      onChange={event => setStatus(event.target.value)}
                    >
                      {['open', 'in_progress', 'blocked', 'done', 'cancelled'].map(item => (
                        <option key={item} value={item}>
                          {statusLabel[item]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="form-actions">
                    <button
                      className="button secondary"
                      type="button"
                      onClick={() => setEditing(false)}
                    >
                      Bỏ chỉnh sửa
                    </button>
                    <button className="button primary" disabled={busy || !title.trim()}>
                      Lưu thay đổi
                    </button>
                  </div>
                </form>
              )}

              {tab === 'overview' && (
                <>
                  <dl className="task-properties">
                    <div>
                      <dt>Người phụ trách</dt>
                      <dd>
                        {task.owner_name ||
                          hub.people.find(person => person.id === task.owner_id)?.display_name ||
                          'Chưa xác định'}
                      </dd>
                    </div>
                    <div>
                      <dt>Hạn hoàn thành</dt>
                      <dd>
                        {dateOnly(task.due_date)}
                        <small>Ngày theo múi giờ không gian, không tự gán giờ</small>
                      </dd>
                    </div>
                    <div>
                      <dt>Dự án</dt>
                      <dd>
                        {hub.projects.find(project => project.id === task.project_id)?.name ||
                          'Dự án hiện tại'}
                      </dd>
                    </div>
                    <div>
                      <dt>Đồng bộ bên ngoài</dt>
                      <dd>
                        {statusLabel[task.sync_state] || 'Chưa xác nhận'}
                        {(task.external_links || []).map(link => {
                          const safe = safeExternalUrl(link.external_url);
                          return safe ? (
                            <div key={link.provider} style={{ marginTop: 4 }}>
                              <a
                                href={safe}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="link-button"
                              >
                                Mở trên{' '}
                                {link.provider === 'trello'
                                  ? 'Trello'
                                  : link.provider === 'google_calendar'
                                    ? 'Google Calendar'
                                    : link.provider}{' '}
                                (v{link.last_synced_version})
                              </a>
                            </div>
                          ) : null;
                        })}
                        <small>Không đồng nghĩa công việc đã hoàn thành</small>
                      </dd>
                    </div>
                  </dl>

                  {(task.drift_reasons?.length || 0) > 0 && (
                    <div className="info-note">
                      Cảnh báo trôi việc: {task.drift_reasons?.join(' · ')}.
                    </div>
                  )}

                  <h3 className="detail-subheading">Mô tả</h3>
                  <p className="description-text">
                    {task.description || 'Chưa có mô tả. Có thể bổ sung thủ công.'}
                  </p>

                  <h3 className="detail-subheading">Đang phụ thuộc</h3>
                  {task.dependencies.length ? (
                    <ul className="dependency-list">
                      {task.dependencies.map((dependency, index) => (
                        <li key={dependency.id || index}>
                          {hub.tasks.find(
                            item => item.id === (dependency.to_task_id || dependency.to_task),
                          )?.title || 'Phụ thuộc đã ghi nhận'}
                          <span>{dependency.state || 'Chưa xác nhận'}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted small-text">Chưa có phụ thuộc đã được xác nhận.</p>
                  )}

                  {task.manual_locks.length > 0 && (
                    <div className="info-note">
                      Trường khóa thủ công:{' '}
                      {task.manual_locks.map(field => fieldLabel[field] || field).join(', ')}.
                    </div>
                  )}

                  <div className="detail-source-preview">
                    <h3 className="detail-subheading">Dấu vết gần nhất</h3>
                    {task.evidence.slice(-1).map(evidence => (
                      <EvidenceCard key={evidence.id} evidence={evidence} />
                    ))}
                    {!task.evidence.length && (
                      <p className="muted small-text">
                        Công việc nhập thủ công, không có trích dẫn hội thoại.
                      </p>
                    )}
                  </div>
                </>
              )}

              {tab === 'evidence' && (
                <div className="evidence-list">
                  {task.evidence.map(evidence => (
                    <EvidenceCard key={evidence.id} evidence={evidence} />
                  ))}
                  {!task.evidence.length && (
                    <div className="empty-small">
                      Chưa có nguồn hội thoại. Công việc thủ công vẫn được lưu với lịch sử riêng.
                    </div>
                  )}
                </div>
              )}

              {tab === 'history' && (
                <div className="history-list">
                  {[...task.history].reverse().map(event => (
                    <article className="history-event" key={event.id}>
                      <span className="history-dot" />
                      <div className="history-event-top">
                        <strong>{operationLabel[event.operation] || 'Thay đổi đã ghi nhận'}</strong>
                        <small>{dateTime(event.created_at)}</small>
                      </div>
                      <p>
                        Phiên bản {event.prior_version} → {event.new_version} ·{' '}
                        {event.actor.startsWith('manual')
                          ? 'Bạn chỉnh sửa'
                          : event.actor === 'fixture' || event.actor === 'DEMO_FIXTURE'
                            ? 'Kịch bản giả lập'
                            : event.actor === 'ai'
                              ? 'Bộ xử lý AI'
                              : 'Bộ xử lý không gian'}
                      </p>
                      {Object.entries(event.patch).map(([key, value]) => (
                        <div className="field-diff" key={key}>
                          <span>{fieldLabel[key] || key}</span>
                          <div>
                            <del>{display(key, event.before?.[key])}</del>
                            <Icon name="arrow" size={13} />
                            <strong>{display(key, value)}</strong>
                          </div>
                        </div>
                      ))}
                    </article>
                  ))}
                  {!task.history.length && (
                    <div className="empty-small">Chưa có thay đổi để hiển thị.</div>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

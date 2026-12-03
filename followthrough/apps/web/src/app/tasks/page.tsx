'use client';
import { useCallback, useEffect, useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { TaskCard } from '@/components/task-card';
import { TaskDetail } from '@/components/task-detail';
import { api, json, dateOnly, statusLabel, type Task } from '@/lib/api';

export default function Tasks() {
  const hub = useHub();
  const [query, setQuery] = useState('');
  const [view, setView] = useState('board');
  const [ownerFilter, setOwnerFilter] = useState('');
  const [projectFilter, setProjectFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [newTask, setNewTask] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [owner, setOwner] = useState('');
  const [due, setDue] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [taskId, setTaskId] = useState<string | null>(null);
  const [digest, setDigest] = useState('');
  const close = useCallback(() => setTaskId(null), []);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const s = params.get('status') || (params.get('view') === 'waiting' ? 'blocked' : '');
    if (['open', 'in_progress', 'blocked', 'done'].includes(s)) setStatusFilter(s);
  }, []);

  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setNewTask(false);
    };
    if (newTask) document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [newTask]);

  const tasks = hub.tasks.filter(
    task =>
      task.status !== 'cancelled' &&
      (!statusFilter || task.status === statusFilter) &&
      (!query ||
        `${task.title} ${task.description}`
          .toLocaleLowerCase('vi')
          .includes(query.toLocaleLowerCase('vi'))) &&
      (!ownerFilter || task.owner_id === ownerFilter) &&
      (!projectFilter || task.project_id === projectFilter),
  );

  const ownerName = hub.people.find(person => person.id === ownerFilter)?.display_name;
  const icsHref = ownerFilter
    ? `/api/v1/calendar/ics?person_id=${encodeURIComponent(ownerFilter)}`
    : '/api/v1/calendar/ics';
  const icsLabel = ownerFilter
    ? ownerName
      ? `Lịch của ${ownerName}`
      : 'Lịch cá nhân'
    : 'Lịch nhóm (.ics)';

  const copyDigest = async () => {
    const text = [
      `📋 DANH SÁCH CÔNG VIỆC (${tasks.length}) — ${
        projectFilter
          ? hub.projects.find(project => project.id === projectFilter)?.name || 'Dự án được chọn'
          : 'Toàn bộ không gian'
      }${query || ownerFilter ? ' · Theo bộ lọc hiện tại' : ''}`,
      ...tasks.map(
        (t, i) =>
          `${i + 1}. [${statusLabel[t.status] || t.status}] ${t.title} — 👤 ${t.owner_name || 'Chưa giao'} · ⏳ ${dateOnly(t.due_date)} (v${t.version})`,
      ),
    ].join('\n');
    setDigest(prev => (prev ? '' : text));
    try {
      if (!navigator.clipboard?.writeText) throw new Error('CLIPBOARD_UNAVAILABLE');
      await navigator.clipboard.writeText(text);
      hub.notify('Đã sao chép bản chốt danh sách công việc.');
    } catch {
      hub.notify(
        'Đã tạo bản chốt để xem bên dưới, nhưng chưa sao chép được. Hãy sao chép thủ công hoặc cấp quyền clipboard.',
      );
    }
  };

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!hub.session) return;
    setBusy(true);
    setError('');
    try {
      const task = await api<Task>(
        '/v1/tasks',
        json({
          project_id: projectFilter || hub.session.project.id,
          title,
          description,
          owner_id: owner || null,
          due_date: due || null,
        }),
      );
      await hub.refresh();
      setNewTask(false);
      setTitle('');
      setDescription('');
      setOwner('');
      setDue('');
      setTaskId(task.id);
      hub.notify('Đã tạo công việc thủ công với nguồn gốc rõ ràng.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page tasks-page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Một mã định danh · Theo dõi xuyên nhiều nguồn</div>
          <h1>Công việc</h1>
          <p>Đưa việc tiến lên, không để cập nhật bị trôi hoặc nhân bản trong hội thoại.</p>
        </div>
        <div className="heading-actions">
          <a
            className="button secondary"
            href={icsHref}
            download={ownerFilter ? 'followthrough-lich-ca-nhan.ics' : 'followthrough.ics'}
          >
            <Icon name="clock" size={16} />
            {icsLabel}
          </a>
          <button type="button" className="button secondary" onClick={copyDigest}>
            <Icon name="source" size={16} />
            Sao chép bản chốt (Zalo/Slack)
          </button>
          <button type="button" className="button primary" onClick={() => setNewTask(true)}>
            <Icon name="plus" size={16} />
            Thêm công việc
          </button>
        </div>
      </div>

      {digest && (
        <section className="digest-preview panel">
          <div className="digest-head">
            <strong>Bản chốt danh sách công việc theo bộ lọc hiện tại</strong>
            <button type="button" className="button ghost small" onClick={() => setDigest('')}>
              Đóng
            </button>
          </div>
          <pre>{digest}</pre>
        </section>
      )}

      <div className="task-toolbar">
        <div className="view-switch" role="group" aria-label="Cách xem công việc">
          {[
            ['board', 'Bảng'],
            ['list', 'Danh sách'],
            ['calendar', 'Theo hạn'],
          ].map(([value, label]) => (
            <button
              type="button"
              className={view === value ? 'active' : ''}
              key={value}
              onClick={() => setView(value)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="task-filters">
          {statusFilter && (
            <button
              type="button"
              className="button secondary small"
              onClick={() => {
                setStatusFilter('');
                history.replaceState(null, '', '/tasks');
              }}
            >
              Đang lọc: {statusLabel[statusFilter] || statusFilter} · Xem tất cả
            </button>
          )}
          <label className="search-field">
            <Icon name="search" size={15} />
            <input
              aria-label="Tìm công việc"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder="Tìm công việc…"
            />
          </label>
          <select
            aria-label="Lọc người phụ trách"
            value={ownerFilter}
            onChange={event => setOwnerFilter(event.target.value)}
          >
            <option value="">Mọi người</option>
            {hub.people.map(person => (
              <option key={person.id} value={person.id}>
                {person.display_name}
              </option>
            ))}
          </select>
          <select
            aria-label="Lọc dự án"
            value={projectFilter}
            onChange={event => setProjectFilter(event.target.value)}
          >
            <option value="">Mọi dự án</option>
            {hub.projects.map(project => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {view === 'board' ? (
        <div className="kanban-board">
          {['open', 'in_progress', 'blocked', 'done'].map(status => (
            <section className={`kanban-column ${status}`} key={status}>
              <div className="kanban-heading">
                <span className={`column-dot ${status}`} />
                <h2>{statusLabel[status]}</h2>
                <span className="column-count">
                  {tasks.filter(task => task.status === status).length}
                </span>
                <button
                  type="button"
                  className="icon-button"
                  onClick={() => setNewTask(true)}
                  aria-label={`Thêm việc ở cột ${statusLabel[status]}`}
                >
                  <Icon name="plus" size={15} />
                </button>
              </div>
              <div className="kanban-cards">
                {tasks
                  .filter(task => task.status === status)
                  .map(task => (
                    <TaskCard key={task.id} task={task} open={setTaskId} />
                  ))}
                {!tasks.some(task => task.status === status) && (
                  <div className="empty-column">
                    {status === 'done'
                      ? 'Những việc đi đến cùng sẽ ở đây.'
                      : 'Chưa có công việc ở bước này.'}
                  </div>
                )}
              </div>
            </section>
          ))}
        </div>
      ) : view === 'list' ? (
        <div className="task-table panel">
          <div className="task-table-header">
            <span>Công việc</span>
            <span>Người phụ trách</span>
            <span>Hạn hoàn thành</span>
            <span>Trạng thái</span>
          </div>
          {tasks.map(task => (
            <button
              type="button"
              key={task.id}
              className="task-table-row"
              onClick={() => setTaskId(task.id)}
            >
              <strong>{task.title}</strong>
              <span>{task.owner_name || 'Chưa giao'}</span>
              <span className="mono">{dateOnly(task.due_date)}</span>
              <span className={`status-badge ${task.status}`}>{statusLabel[task.status]}</span>
            </button>
          ))}
          {!tasks.length && <div className="empty-small">Không có công việc khớp bộ lọc.</div>}
        </div>
      ) : (
        <div className="calendar-list panel">
          <div className="section-title">
            <h2>Hạn hoàn thành đã ghi nhận</h2>
            <span className="tag neutral">Theo ngày · {hub.session?.workspace.timezone}</span>
          </div>
          {[...tasks]
            .sort((a, b) => (a.due_date || '9999').localeCompare(b.due_date || '9999'))
            .map(task => (
              <button
                type="button"
                key={task.id}
                onClick={() => setTaskId(task.id)}
                className="calendar-row"
              >
                <span className="calendar-date">{dateOnly(task.due_date)}</span>
                <strong>{task.title}</strong>
                <span className={`status-badge ${task.status}`}>{statusLabel[task.status]}</span>
              </button>
            ))}
          <p className="calendar-note">
            Chỉ hiển thị hạn đã có; không tự suy ra giờ hay tạo lịch bên ngoài.
          </p>
        </div>
      )}

      {newTask && (
        <div className="modal-backdrop">
          <form
            className="task-create modal"
            onSubmit={create}
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-title"
          >
            <div className="modal-heading">
              <div>
                <span className="tag neutral">Thủ công · Không cần AI</span>
                <h2 id="create-title" style={{ marginTop: 8 }}>
                  Tạo công việc mới
                </h2>
              </div>
              <button
                type="button"
                className="icon-button"
                onClick={() => setNewTask(false)}
                aria-label="Đóng tạo công việc"
              >
                <Icon name="close" />
              </button>
            </div>
            <label>
              Tên công việc
              <input
                required
                autoFocus
                maxLength={300}
                disabled={busy}
                value={title}
                onChange={event => setTitle(event.target.value)}
                placeholder="Ví dụ: Hoàn thiện bản thảo nghiên cứu"
              />
            </label>
            <label>
              Mô tả
              <textarea
                disabled={busy}
                maxLength={5000}
                value={description}
                onChange={event => setDescription(event.target.value)}
                placeholder="Điều cần làm và kết quả mong đợi"
                rows={3}
              />
            </label>
            <div className="form-two">
              <label>
                Người phụ trách
                <select
                  value={owner}
                  disabled={busy}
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
                  disabled={busy}
                  onChange={event => setDue(event.target.value)}
                />
              </label>
            </div>
            <p className="form-help">
              Chưa rõ người hay hạn? Để trống thay vì đoán. Công việc sẽ được lưu trong không gian
              hiện tại.
            </p>
            {error && (
              <div className="error-box" role="alert">
                {error}
              </div>
            )}
            <div className="form-actions">
              <button type="button" className="button secondary" onClick={() => setNewTask(false)}>
                Để sau
              </button>
              <button type="submit" disabled={busy || !title.trim()} className="button primary">
                {busy ? 'Đang lưu…' : 'Tạo công việc'}
              </button>
            </div>
          </form>
        </div>
      )}

      {taskId && <TaskDetail id={taskId} close={close} />}
    </div>
  );
}

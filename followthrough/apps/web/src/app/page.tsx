'use client';
import Link from 'next/link';
import { useCallback, useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { TaskCard } from '@/components/task-card';
import { TaskDetail } from '@/components/task-detail';
import { FirstSteps } from '@/components/first-steps';
import { CoordinationPanel } from '@/components/coordination-panel';
import { AnalyticsPanel } from '@/components/analytics-panel';
import { dateOnly, statusLabel } from '@/lib/api';

export default function Today() {
  const hub = useHub();
  const [taskId, setTaskId] = useState<string | null>(null);
  const [digest, setDigest] = useState('');
  const close = useCallback(() => setTaskId(null), []);

  const pending = hub.proposals.filter(proposal => proposal.status === 'pending');
  const active = hub.tasks.filter(task => !['done', 'cancelled'].includes(task.status));
  const done = hub.tasks.filter(task => task.status === 'done');
  const drifting = active.filter(
    task =>
      task.drift_risk === 'high' ||
      ((task.deadline_changes || 0) > 0 && task.drift_risk === 'medium'),
  );
  const now = new Intl.DateTimeFormat('vi-VN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(new Date());

  const buildDigest = async () => {
    const lines = [
      `📋 BẢN CHỐT CÔNG VIỆC — Toàn bộ không gian (${now})`,
      `• Đang mở: ${active.length} việc | Cần duyệt: ${pending.length} đề xuất | Hoàn thành: ${done.length} việc`,
      '',
      ...active.map(
        (t, idx) =>
          `${idx + 1}. [${statusLabel[t.status] || t.status}] ${t.title}\n   👤 Phụ trách: ${t.owner_name || 'Chưa gán'} · ⏳ Hạn: ${dateOnly(t.due_date)} · (v${t.version})`,
      ),
    ];
    if (done.length > 0) {
      lines.push(
        '',
        '✅ Đã hoàn thành gần đây:',
        ...done.slice(0, 5).map(t => `• ${t.title} (${t.owner_name || 'Đã chốt'})`),
      );
    }
    const text = lines.join('\n');
    setDigest(prev => (prev ? '' : text));
    try {
      if (!navigator.clipboard?.writeText) throw new Error('CLIPBOARD_UNAVAILABLE');
      await navigator.clipboard.writeText(text);
      hub.notify('Đã sao chép bản chốt công việc.');
    } catch {
      hub.notify(
        'Đã tạo bản chốt để xem bên dưới, nhưng chưa sao chép được. Hãy sao chép thủ công hoặc cấp quyền clipboard.',
      );
    }
  };

  return (
    <div className="page today-page">
      <FirstSteps />

      <div className="page-heading">
        <div>
          <div className="page-meta-line">{now}</div>
          <h1>Một ngày rõ việc.</h1>
          <p>Điều đã hứa, điều đang chờ, điều cần bạn quyết định.</p>
        </div>
        <div className="heading-actions">
          <a className="button secondary" href="/api/v1/calendar/ics" download="followthrough.ics">
            <Icon name="clock" size={16} />
            Lịch nhóm (.ics)
          </a>
          {hub.session && (
            <a
              className="button secondary"
              href={`/api/v1/calendar/ics?person_id=${encodeURIComponent(hub.session.person.id)}`}
              download="followthrough-cua-toi.ics"
            >
              <Icon name="clock" size={16} />
              Lịch của tôi
            </a>
          )}
          <button type="button" className="button secondary" onClick={buildDigest}>
            <Icon name="source" size={16} />
            Sao chép bản chốt (Zalo/Slack)
          </button>
          <Link className="button primary" href="/tasks">
            <Icon name="tasks" size={16} />
            Xem tất cả công việc
          </Link>
        </div>
      </div>

      {digest && (
        <section className="digest-preview panel">
          <div className="digest-head">
            <strong>Bản chốt sẵn sàng dán vào Zalo / Slack / Email</strong>
            <button type="button" className="button ghost small" onClick={() => setDigest('')}>
              Đóng
            </button>
          </div>
          <pre>{digest}</pre>
        </section>
      )}

      <section className="overview-strip" aria-label="Tổng quan trạng thái hôm nay">
        <Link href="/tasks" className="metric tone-cobalt">
          <div className="metric-label">
            <span className="metric-badge">
              <Icon name="today" size={16} />
            </span>
            <span>Đến hạn hôm nay</span>
          </div>
          <strong>{hub.brief?.due_today.length || 0}</strong>
          <small>Theo hạn đã ghi nhận</small>
        </Link>
        <Link href="/tasks?status=blocked" className="metric tone-amber">
          <div className="metric-label">
            <span className="metric-badge">
              <Icon name="clock" size={16} />
            </span>
            <span>Đang chờ</span>
          </div>
          <strong>
            {hub.brief?.waiting.length || hub.tasks.filter(task => task.status === 'blocked').length}
          </strong>
          <small>Cần thông tin hoặc hỗ trợ</small>
        </Link>
        <Link href="/inbox" className="metric tone-coral">
          <div className="metric-label">
            <span className="metric-badge">
              <Icon name="inbox" size={16} />
            </span>
            <span>Cần bạn duyệt</span>
          </div>
          <strong>{pending.length}</strong>
          <small>Chưa ghi sổ khi chưa duyệt</small>
        </Link>
        <Link href="/tasks?status=done" className="metric tone-emerald">
          <div className="metric-label">
            <span className="metric-badge">
              <Icon name="check" size={16} />
            </span>
            <span>Đã hoàn thành</span>
          </div>
          <strong>{done.length}</strong>
          <small>Trong không gian hiện tại</small>
        </Link>
      </section>

      <div className="today-grid">
        <div className="today-main">
          <section className="daily-focus">
            <div className="section-title">
              <h2>Nhịp làm việc hôm nay</h2>
              <span className="tag neutral">{active.length} việc đang mở</span>
            </div>

            <div className="brief-banner">
              <strong>Tổng hợp ưu tiên theo dữ liệu thật</strong>
              <p>
                {hub.brief?.summary ||
                  'Xem lại công việc đến hạn và gỡ vướng những việc đang chờ. Các ưu tiên dựa trên hạn và trạng thái được ghi nhận, không phải dự đoán AI.'}
              </p>
              <div className="brief-label">Nguồn: hạn và trạng thái trong không gian · Không suy diễn</div>
            </div>

            {drifting.length > 0 && (
              <div className="drift-alert-strip">
                <strong>Cảnh báo trôi việc ({drifting.length})</strong>
                <div className="drift-alert-items">
                  {drifting.map(task => (
                    <button
                      key={task.id}
                      type="button"
                      className="drift-alert-item"
                      onClick={() => setTaskId(task.id)}
                    >
                      <span>{task.title}</span>
                      <small>{(task.drift_reasons || []).join(' · ')}</small>
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="section-subtitle">
              <h3>Công việc đang cần tiến lên</h3>
              <Link href="/tasks">
                Mở bảng công việc <Icon name="arrow" size={14} />
              </Link>
            </div>

            <div className="focus-task-list">
              {active.slice(0, 4).map(task => (
                <TaskCard key={task.id} task={task} open={setTaskId} />
              ))}
              {!active.length && (
                <div className="empty-small">
                  Mọi việc đang được đóng lại. Bạn có thể ghi nhận công việc mới khi cần.
                </div>
              )}
            </div>
          </section>

          <CoordinationPanel onOpenTask={setTaskId} />
          <AnalyticsPanel />

          <section className="workspace-progress panel">
            <div className="section-title">
              <h2>Bức tranh chung theo dự án</h2>
              <Link href="/projects">
                Xem dự án <Icon name="arrow" size={14} />
              </Link>
            </div>
            {hub.projects.map(project => {
              const tasks = hub.tasks.filter(
                task => task.project_id === project.id && task.status !== 'cancelled',
              );
              const completed = tasks.filter(task => task.status === 'done').length;
              return (
                <div className="project-progress-row" key={project.id}>
                  <div className="project-progress-body">
                    <strong>{project.name}</strong>
                    <p>
                      {tasks.length} công việc · {completed} hoàn thành
                    </p>
                    <div className="progress-track">
                      <span
                        style={{
                          width: `${tasks.length ? (completed / tasks.length) * 100 : 0}%`,
                        }}
                      />
                    </div>
                  </div>
                  <span className="progress-fraction">
                    {completed}/{tasks.length}
                  </span>
                </div>
              );
            })}
          </section>
        </div>

        <aside className="today-aside">
          <section className="capture-spotlight">
            <h2>Hội thoại không chỉ để đọc rồi quên.</h2>
            <p>
              Đưa ghi chú hoặc ảnh chụp chat vào, kiểm tra thay đổi đề xuất và đối chiếu câu gốc
              trước khi duyệt.
            </p>
            <Link href="/capture" className="button primary wide">
              <span>Ghi nhận hội thoại</span>
              <Icon name="arrow" size={16} />
            </Link>
            <small>Chỉ xử lý sau khi bạn xác nhận đồng ý</small>
          </section>

          <section className="review-preview panel">
            <div className="section-title">
              <h2>Góc cần quyết định</h2>
              <span className="count-circle">{pending.length}</span>
            </div>
            {pending.length ? (
              pending.slice(0, 2).map(proposal => (
                <Link href="/inbox" className="review-preview-item" key={proposal.id}>
                  <span className="review-mark">?</span>
                  <div>
                    <strong>{proposal.title}</strong>
                    <small>{proposal.uncertainties[0] || 'Chờ bạn kiểm tra bằng chứng và duyệt'}</small>
                  </div>
                  <Icon name="arrow" size={14} />
                </Link>
              ))
            ) : (
              <div className="calm-empty">
                <span>✓</span>
                <strong>Chưa có điều cần duyệt</strong>
                <p>Đề xuất mới sẽ xuất hiện ở đây, không âm thầm thay đổi việc của bạn.</p>
              </div>
            )}
          </section>

          <div className="model-note">
            <span className="model-note-dot" />
            <div>
              <strong>
                {hub.ready?.llm_configured ? 'AI đã được cấu hình' : 'Chế độ dùng thử minh bạch'}
              </strong>
              <p>
                {hub.ready?.llm_configured
                  ? 'Cấu hình không đồng nghĩa kết nối đã được kiểm chứng.'
                  : 'Chưa có AI trực tiếp. Nhập việc thủ công luôn dùng được; kịch bản cố định dùng DEMO_FIXTURE.'}
              </p>
              <Link href="/integrations">
                Xem trạng thái thật <Icon name="arrow" size={12} />
              </Link>
            </div>
          </div>
        </aside>
      </div>

      {taskId && <TaskDetail id={taskId} close={close} />}
    </div>
  );
}

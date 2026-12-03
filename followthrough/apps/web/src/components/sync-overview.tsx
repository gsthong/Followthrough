'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { useHub } from './workspace';
import { api, dateOnly, statusLabel } from '@/lib/api';

type Destination = {
  provider: string;
  state: string;
  external_url: string | null;
  version: number | null;
  error: string | null;
};

type Snapshot = {
  project_id: string;
  providers: {
    provider: string;
    status: string;
    write_authorized: boolean;
    last_error: string | null;
  }[];
  tasks: {
    task_id: string;
    title: string;
    status: string;
    version: number;
    owner_id: string | null;
    due_date: string | null;
    destinations: Destination[];
  }[];
  limits: { tasks: number };
  notice: string;
};

const providerName = (value: string) =>
  (
    {
      trello: 'Trello',
      'google-calendar': 'Google Calendar',
      google_calendar: 'Google Calendar',
      calendar: 'Google Calendar',
      slack: 'Slack',
    } as Record<string, string>
  )[value] || value;

const stateName = (value: string) =>
  (
    {
      setup_required: 'Cần thiết lập',
      queued: 'Trong hàng đợi',
      pending: 'Chờ đồng bộ',
      running: 'Đang đồng bộ',
      sent: 'Đã gửi yêu cầu',
      synced: 'Đã đồng bộ',
      conflict: 'Có xung đột',
      reconciliation: 'Cần đối soát',
      failed: 'Đồng bộ thất bại',
      connected: 'Đã kết nối',
      degraded: 'Kết nối gián đoạn',
      paused: 'Tạm dừng',
      not_connected: 'Chưa kết nối',
    } as Record<string, string>
  )[value] || 'Chưa xác nhận';

function safeExternal(value: string | null) {
  if (!value) return null;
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

export function SyncOverview({ projectId }: { projectId: string }) {
  const hub = useHub();
  const [data, setData] = useState<Snapshot | null>(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const version = useRef(0);
  const scope = `${hub.session?.workspace.id || ''}:${hub.session?.person.id || ''}:${hub.generation}:${projectId}`;
  const [loadedScope, setLoadedScope] = useState('');

  useEffect(() => {
    const current = ++version.current;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | null = null;
    setData(null);
    setError('');
    const load = async () => {
      if (!projectId) return;
      try {
        const result = await api<Snapshot>(
          `/v1/projects/${encodeURIComponent(projectId)}/sync-status`,
          { signal: controller.signal },
        );
        if (current !== version.current || controller.signal.aborted) return;
        if (result.project_id !== projectId) throw new Error('Phản hồi không khớp dự án đang xem.');
        setData(result);
        setLoadedScope(scope);
        setError('');
      } catch (err) {
        if (current === version.current && !controller.signal.aborted)
          setError((err as Error).message);
      } finally {
        if (current === version.current && !controller.signal.aborted) {
          timer = setTimeout(() => {
            const check = () => {
              if (controller.signal.aborted) return;
              if (document.visibilityState === 'visible') void load();
              else timer = setTimeout(check, 5000);
            };
            check();
          }, 5000);
        }
      }
    };
    void load();
    return () => {
      version.current++;
      controller.abort();
      if (timer) clearTimeout(timer);
    };
  }, [scope, projectId, retry]);

  const snapshot = loadedScope === scope ? data : null;
  const providers = snapshot?.providers || [];
  const destinations = snapshot?.tasks.flatMap(task => task.destinations) || [];
  const problems = destinations.filter(
    destination =>
      ['failed', 'conflict', 'reconciliation'].includes(destination.state) || !!destination.error,
  ).length;
  const verified =
    providers.length > 0 &&
    providers.every(
      provider => provider.status === 'connected' && provider.write_authorized && !provider.last_error,
    ) &&
    destinations.length > 0 &&
    snapshot?.tasks.every(task => task.destinations.length >= providers.length) &&
    destinations.every(destination => destination.state === 'synced' && !destination.error);

  return (
    <section className="panel sync-panel" aria-label="Đồng bộ theo từng nơi nhận">
      <div className="section-title">
        <h2>Đồng bộ tới từng nơi nhận</h2>
        <button
          type="button"
          className="button secondary small"
          disabled={!projectId}
          onClick={() => setRetry(value => value + 1)}
        >
          Kiểm tra đồng bộ
        </button>
      </div>
      <p className="small-text muted">
        Trạng thái công việc và trạng thái gửi ra ngoài là hai việc khác nhau. Trello thành công
        không có nghĩa Google Calendar đã đồng bộ. Không tự tạo kết nối từ bảng này.
      </p>

      {error && (
        <div className="error-box" role="alert">
          {error}
          <p>Chưa xác nhận trạng thái mới nhất. Dữ liệu cũ nếu còn hiển thị không được coi là thành công mới.</p>
        </div>
      )}

      {!snapshot && !error && (
        <p className="small-text muted" role="status" style={{ marginTop: 10 }}>
          {projectId ? 'Đang lấy trạng thái đồng bộ thật từ máy chủ…' : 'Chọn dự án để xem trạng thái.'}
        </p>
      )}

      {snapshot && (
        <>
          <div className="sync-providers">
            {providers.map(provider => (
              <article key={provider.provider} className="sync-provider-card">
                <h3>{providerName(provider.provider)}</h3>
                <p>{stateName(provider.status)}</p>
                <p>{provider.write_authorized ? 'Đã cấp quyền ghi' : 'Chưa cấp quyền ghi'}</p>
                {provider.last_error && <p className="sync-provider-error">{provider.last_error}</p>}
              </article>
            ))}
          </div>

          <div className="info-note" role="status">
            {error
              ? 'Trạng thái hiện tại chưa xác nhận.'
              : problems
                ? `${problems} đích đang lỗi, xung đột hoặc cần đối soát. Không thể coi toàn bộ đã đồng bộ.`
                : verified
                  ? 'Các đích được liệt kê đã xác nhận đồng bộ cho dữ liệu hiển thị.'
                  : 'Chưa xác nhận toàn bộ đích đã đồng bộ. Kiểm tra từng dòng bên dưới.'}
          </div>

          <details open className="sync-details">
            <summary>Chi tiết theo công việc ({snapshot.tasks.length})</summary>
            <div className="sync-task-list">
              {snapshot.tasks.map(task => (
                <article key={task.task_id} className="sync-task-row">
                  <strong>{task.title}</strong>
                  <p className="sync-task-meta">
                    {statusLabel[task.status] || 'Chưa xác nhận'} · v{task.version} ·{' '}
                    {dateOnly(task.due_date)}
                  </p>
                  <div className="sync-dest-grid">
                    {task.destinations.map(destination => {
                      const url = safeExternal(destination.external_url);
                      return (
                        <div key={destination.provider} className="sync-dest-card">
                          <strong>
                            {providerName(destination.provider)} · {stateName(destination.state)}
                          </strong>
                          <p>Phiên bản đích: {destination.version ?? 'Chưa xác nhận'}</p>
                          {destination.error && (
                            <p className="sync-provider-error">{destination.error}</p>
                          )}
                          {url && (
                            <a
                              href={url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="link-button"
                              style={{ marginTop: 6 }}
                            >
                              Mở {providerName(destination.provider)}
                            </a>
                          )}
                          {destination.external_url && !url && (
                            <p className="muted">Không mở liên kết ngoài danh sách cho phép.</p>
                          )}
                        </div>
                      );
                    })}
                    {!task.destinations.length && (
                      <p className="small-text muted">
                        Chưa có nơi nhận được ghi nhận cho công việc này.
                      </p>
                    )}
                  </div>
                </article>
              ))}
            </div>
          </details>

          {!snapshot.tasks.length && (
            <p className="empty-small">Chưa có công việc trong phạm vi đồng bộ này.</p>
          )}
          <p className="small-text muted" style={{ marginTop: 14 }}>
            {snapshot.notice} Tối đa {snapshot.limits.tasks} công việc trong phản hồi.
          </p>
          <Link href="/integrations" className="link-button" style={{ marginTop: 10 }}>
            Xem thiết lập và quyền kết nối
          </Link>
        </>
      )}
    </section>
  );
}

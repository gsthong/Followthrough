'use client';
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useHub } from '@/components/workspace';
import { TaskDetail } from '@/components/task-detail';
import { SyncOverview } from '@/components/sync-overview';
import { Icon } from '@/components/icons';
import { api, json, dateOnly, statusLabel } from '@/lib/api';

type Node = {
  id: string;
  type: 'task' | 'person' | 'source' | 'proposal';
  label: string;
  status?: string;
  due_date?: string | null;
  version?: number;
};
type Edge = {
  source: string;
  target: string;
  type: 'depends_on' | 'assigned_to' | 'supported_by' | 'proposes_change';
};
type Graph = {
  nodes: Node[];
  edges: Edge[];
  analysis: {
    ready_task_ids: string[];
    blocked_task_ids: string[];
    blocker_chains: { task_id: string; chain: string[]; reason: string }[];
    recommended_order: { task_id: string; reasons: string[] }[];
    cycles: unknown[];
    conflicts: unknown[];
    orphan_task_ids: string[];
  };
  limits: unknown;
  notice: string;
  project: { id: string; name: string };
};

const types = {
  task: 'Công việc',
  person: 'Người phụ trách',
  source: 'Nguồn',
  proposal: 'Đề xuất',
};

const relations = {
  depends_on: 'phụ thuộc',
  assigned_to: 'giao cho',
  supported_by: 'có nguồn',
  proposes_change: 'đề xuất sửa',
};

const reasonLabel: Record<string, string> = {
  DEPENDENCIES_BEFORE_DEPENDENTS: 'Làm tiền đề trước việc phụ thuộc',
  DUE_DATE_THEN_DIRECT_UNBLOCK_COUNT: 'Ưu tiên hạn gần, sau đó việc mở khóa nhiều việc khác',
  TASK_MARKED_BLOCKED: 'Công việc đang được đánh dấu chờ',
  PREREQUISITE_OUTSIDE_RETRIEVED_SCOPE: 'Chưa đủ dữ liệu về việc tiền đề',
  DEPENDENCY_CYCLE: 'Có vòng lặp phụ thuộc, cần xem xét',
  CANCELLED_PREREQUISITE_REQUIRES_REVIEW: 'Việc tiền đề đã hủy, cần xác nhận lại',
  WAITING_ON_PREREQUISITE: 'Đang chờ hoàn thành việc tiền đề',
};

export default function Workflow() {
  const hub = useHub();
  const [projectId, setProjectId] = useState('');
  const [graph, setGraph] = useState<Graph | null>(null);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [target, setTarget] = useState('');
  const [prerequisite, setPrerequisite] = useState('');
  const [mutating, setMutating] = useState(false);
  const [mutationError, setMutationError] = useState('');
  const version = useRef(0);
  const close = useCallback(() => setTaskId(null), []);

  useEffect(() => {
    setProjectId(hub.session?.project.id || '');
    setGraph(null);
    setTaskId(null);
    setSelected(null);
    setAll(false);
  }, [hub.session?.workspace.id, hub.generation, hub.session?.project.id]);

  useEffect(() => {
    const current = ++version.current;
    const controller = new AbortController();
    setGraph(null);
    setSelected(null);
    setError('');
    if (!projectId) {
      setBusy(false);
      return () => controller.abort();
    }
    setBusy(true);
    api<Graph>(`/v1/projects/${encodeURIComponent(projectId)}/graph`, { signal: controller.signal })
      .then(value => {
        if (current === version.current) setGraph(value);
      })
      .catch(err => {
        if (current === version.current && !controller.signal.aborted)
          setError((err as Error).message);
      })
      .finally(() => {
        if (current === version.current) setBusy(false);
      });
    return () => {
      version.current++;
      controller.abort();
    };
  }, [projectId, revision, hub.generation, hub.session?.workspace.id]);

  useEffect(() => {
    setTarget('');
    setPrerequisite('');
    setMutationError('');
    setMutating(false);
  }, [projectId, hub.generation, hub.session?.workspace.id]);

  const dependency = async (task: string, required: string, remove = false) => {
    const record = hub.tasks.find(item => item.id === task);
    if (!record || mutating) return;
    const current = version.current;
    setMutating(true);
    setMutationError('');
    try {
      await api(
        `/v1/tasks/${encodeURIComponent(task)}/dependencies${
          remove ? `/${encodeURIComponent(required)}?expected_version=${record.version}` : ''
        }`,
        remove
          ? { method: 'DELETE' }
          : json({ expected_version: record.version, depends_on_task_id: required }),
      );
      if (current !== version.current) return;
      await hub.refresh();
      if (current !== version.current) return;
      setRevision(value => value + 1);
      hub.notify(
        remove
          ? 'Đã gỡ quan hệ phụ thuộc theo yêu cầu của bạn.'
          : 'Đã thêm quan hệ phụ thuộc theo yêu cầu của bạn.',
      );
      setTarget('');
      setPrerequisite('');
    } catch (err) {
      if (current === version.current) setMutationError((err as Error).message);
    } finally {
      if (current === version.current) setMutating(false);
    }
  };

  const projectTasks = hub.tasks.filter(task => task.project_id === projectId);
  const sources = hub.sources.filter(source => source.project_id === projectId);
  const taskIds = new Set(projectTasks.map(task => task.id));
  const proposals = hub.proposals.filter(
    proposal =>
      proposal.status === 'pending' &&
      (proposal.project_id
        ? proposal.project_id === projectId
        : proposal.target_id
          ? taskIds.has(proposal.target_id)
          : false),
  );
  const succeeded = sources.filter(source => source.job?.state === 'succeeded').length;
  const syncing = projectTasks.filter(task => task.sync_state === 'pending').length;
  const synced = projectTasks.filter(task => task.sync_state === 'synced').length;

  const nodes = (graph?.nodes || []).filter(node => all || node.type === 'task').slice(0, 40);
  const ids = new Set(nodes.map(node => node.id));
  const edges = (graph?.edges || []).filter(edge => ids.has(edge.source) && ids.has(edge.target));
  const name = (id: string) =>
    graph?.nodes.find(node => node.id === id)?.label ||
    hub.tasks.find(task => task.id === id)?.title ||
    'Công việc chưa hiển thị';

  const positions = new Map<string, { x: number; y: number }>();
  const ranks = new Map<string, number>();
  const ordered = [...nodes].sort((a, b) => a.id.localeCompare(b.id));
  for (const node of ordered) ranks.set(node.id, 0);
  for (let pass = 0; pass < Math.min(nodes.length, 8); pass++) {
    let changed = false;
    for (const edge of edges.filter(item => item.type === 'depends_on')) {
      const rank = Math.min(3, (ranks.get(edge.target) || 0) + 1);
      if (rank > (ranks.get(edge.source) || 0)) {
        ranks.set(edge.source, rank);
        changed = true;
      }
    }
    if (!changed) break;
  }

  const rows = [0, 0, 0, 0];
  for (const node of ordered) {
    const rank =
      node.type === 'task'
        ? ranks.get(node.id) || 0
        : node.type === 'person'
          ? 1
          : node.type === 'source'
            ? 2
            : 3;
    positions.set(node.id, { x: 24 + rank * 244, y: 36 + rows[rank]++ * 108 });
  }
  const height = Math.max(240, Math.max(...rows, 1) * 108 + 28);

  const open = (node: Node) => {
    setSelected(node.id);
    if (node.type === 'task') setTaskId(node.id);
  };

  const chosen = graph?.nodes.find(node => node.id === selected);

  const nodeStripe = (node: Node) => {
    if (node.type !== 'task') return '#526075';
    if (node.status === 'done') return '#156A43';
    if (node.status === 'blocked') return '#D97706';
    if (node.status === 'in_progress') return '#1548D8';
    return '#64748B';
  };

  return (
    <div className="page workflow-page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Từ nguồn hội thoại đến phụ thuộc và bàn giao</div>
          <h1>Luồng công việc</h1>
          <p>Một luồng xuyên suốt: kiểm tra từng bước, phụ thuộc giữa công việc và đích đồng bộ.</p>
        </div>
        <Link className="button primary" href="/capture">
          Ghi nhận nguồn <Icon name="arrow" size={16} />
        </Link>
      </div>

      <div className="wf-controls">
        <label className="wf-select-label">
          Dự án đang xem
          <select value={projectId} onChange={event => setProjectId(event.target.value)}>
            {hub.projects.map(project => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="button secondary small"
          disabled={busy || !projectId}
          onClick={() => setRevision(value => value + 1)}
        >
          Cập nhật sơ đồ
        </button>
        <label className="wf-toggle">
          <input
            type="checkbox"
            checked={all}
            onChange={event => setAll(event.target.checked)}
          />
          Hiện thêm người, nguồn và đề xuất
        </label>
      </div>

      <section aria-label="Các bước của luồng công việc" className="wf-stepper">
        {[
          ['Nguồn đã ghi nhận', String(sources.length), 'Không phải số tin nhắn ngoài ứng dụng'],
          ['Xử lý nguồn', String(succeeded), 'Job thành công; không mặc định live AI'],
          ['Cần duyệt', String(proposals.length), 'Đề xuất thuộc dự án này'],
          ['Công việc chính', String(projectTasks.length), 'Trạng thái thật trong dự án'],
          ['Đồng bộ ngoài', `${synced} / ${syncing}`, 'Đã đồng bộ / đang chờ'],
          ['Bàn giao', 'Tải bản chốt', 'Xuất khi bạn chủ động chọn'],
        ].map(([title, count, description], index) => (
          <article key={title} className="wf-step">
            <span className="wf-step-num">0{index + 1}</span>
            <h2>{title}</h2>
            {index === 5 ? (
              <a
                className="link-button"
                href={`/api/v1/projects/${encodeURIComponent(projectId)}/handover.md`}
                download="ban-giao.md"
              >
                {count}
                <Icon name="arrow" size={14} />
              </a>
            ) : (
              <strong>{count}</strong>
            )}
            <p>{description}</p>
          </article>
        ))}
      </section>

      <SyncOverview projectId={projectId} />

      {busy && (
        <div className="loading" role="status">
          <span className="spinner" />
          Đang lấy sơ đồ từ dữ liệu dự án…
        </div>
      )}

      {error && (
        <div className="error-box" role="alert">
          {error}
          <p>Không suy diễn sơ đồ thay thế khi dữ liệu chưa có. Có thể thử cập nhật lại.</p>
        </div>
      )}

      {graph && (
        <>
          <section className="panel wf-section">
            <h2>Thêm phụ thuộc đã xác nhận</h2>
            <p className="small-text muted" style={{ marginTop: 4 }}>
              Chỉ thêm khi bạn xác nhận việc thứ nhất cần chờ việc thứ hai. Thao tác này sửa dữ liệu
              thật, có kiểm tra phiên bản và chu trình; không phải AI tự suy ra.
            </p>
            <form
              className="wf-dep-form"
              onSubmit={event => {
                event.preventDefault();
                void dependency(target, prerequisite);
              }}
            >
              <label>
                Công việc cần chờ
                <select
                  required
                  disabled={mutating}
                  value={target}
                  onChange={event => {
                    setTarget(event.target.value);
                    setPrerequisite('');
                  }}
                >
                  <option value="">Chọn công việc</option>
                  {projectTasks.map(task => (
                    <option key={task.id} value={task.id}>
                      {task.title}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Phải xong công việc này trước
                <select
                  required
                  disabled={mutating}
                  value={prerequisite}
                  onChange={event => setPrerequisite(event.target.value)}
                >
                  <option value="">Chọn điều kiện trước</option>
                  {projectTasks
                    .filter(task => task.id !== target)
                    .map(task => (
                      <option key={task.id} value={task.id}>
                        {task.title}
                      </option>
                    ))}
                </select>
              </label>
              <button
                type="submit"
                className="button secondary"
                disabled={mutating || !target || !prerequisite || target === prerequisite}
              >
                {mutating ? 'Đang cập nhật…' : 'Xác nhận thêm phụ thuộc'}
              </button>
            </form>

            {mutationError && (
              <div className="error-box" role="alert">
                {mutationError}
                <button
                  type="button"
                  onClick={() => {
                    void hub.refresh();
                    setRevision(value => value + 1);
                  }}
                >
                  Tải phiên bản mới nhất
                </button>
              </div>
            )}

            {graph.edges.some(edge => edge.type === 'depends_on') && (
              <details className="wf-details">
                <summary>Quan hệ phụ thuộc hiện có · có thể gỡ thủ công</summary>
                {graph.edges
                  .filter(edge => edge.type === 'depends_on')
                  .map((edge, index) => (
                    <div className="wf-edge-row" key={`${edge.source}-${edge.target}-${index}`}>
                      <span>
                        {name(edge.source)} · chờ · {name(edge.target)}
                      </span>
                      <button
                        type="button"
                        className="button ghost small"
                        disabled={mutating}
                        onClick={() => void dependency(edge.source, edge.target, true)}
                      >
                        Xác nhận gỡ
                      </button>
                    </div>
                  ))}
              </details>
            )}
          </section>

          <section className="panel wf-section">
            <div className="section-title">
              <h2>Phụ thuộc &amp; nguồn của cùng công việc</h2>
              <span className="tag neutral">{nodes.length} nút hiển thị</span>
            </div>
            <p className="small-text muted" style={{ marginBottom: 14 }}>
              {graph.notice} Mũi tên “phụ thuộc” đi từ công việc tới việc nó cần chờ. Sơ đồ chỉ là
              góc nhìn dữ liệu, không tự thay đổi công việc.
            </p>

            {graph.nodes.filter(node => all || node.type === 'task').length > 40 && (
              <div className="info-note" role="status" style={{ marginBottom: 14 }}>
                Chỉ hiển thị 40 nút đầu để giữ sơ đồ dễ đọc. Danh sách ưu tiên và phân tích vẫn dùng
                phản hồi có giới hạn từ máy chủ.
              </div>
            )}

            <div className="wf-canvas-wrap">
              <svg
                viewBox={`0 0 1000 ${height}`}
                style={{ display: 'block', width: 1000, height }}
                aria-label="Sơ đồ phụ thuộc; có danh sách nút tương đương ngay bên dưới"
                role="img"
              >
                <defs>
                  <marker
                    id="workflow-arrow"
                    markerWidth="7"
                    markerHeight="7"
                    refX="6"
                    refY="3.5"
                    orient="auto"
                  >
                    <path d="M0 0L7 3.5L0 7" fill="#EA580C" />
                  </marker>
                </defs>
                {edges.map((edge, index) => {
                  const a = positions.get(edge.source)!,
                    b = positions.get(edge.target)!;
                  return (
                    <g key={`${edge.source}-${edge.target}-${index}`}>
                      <path
                        d={`M${a.x + 105},${a.y + 68} Q${(a.x + b.x) / 2 + 105},${(a.y + b.y) / 2 + 92} ${b.x + 105},${b.y + 68}`}
                        fill="none"
                        stroke={edge.type === 'depends_on' ? '#EA580C' : '#94A3B8'}
                        strokeWidth={edge.type === 'depends_on' ? '1.8' : '1.2'}
                        markerEnd="url(#workflow-arrow)"
                      />
                      <text
                        x={(a.x + b.x) / 2 + 105}
                        y={(a.y + b.y) / 2 + 78}
                        textAnchor="middle"
                        fill="#526075"
                        fontSize="11"
                      >
                        {relations[edge.type]}
                      </text>
                    </g>
                  );
                })}
                {nodes.map(node => {
                  const p = positions.get(node.id)!;
                  const stripe = nodeStripe(node);
                  return (
                    <g
                      key={node.id}
                      role="button"
                      tabIndex={0}
                      aria-label={`${types[node.type]}: ${node.label}`}
                      onClick={() => open(node)}
                      onKeyDown={event => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          open(node);
                        }
                      }}
                      style={{ cursor: 'pointer' }}
                    >
                      <rect
                        x={p.x}
                        y={p.y}
                        width="216"
                        height="72"
                        rx="6"
                        fill={node.type === 'task' ? '#FFFFFF' : '#F8F9FA'}
                        stroke={selected === node.id ? '#1548D8' : '#CBD2D9'}
                        strokeWidth={selected === node.id ? 2 : 1}
                      />
                      <rect x={p.x} y={p.y} width="4" height="72" rx="2" fill={stripe} />
                      <text x={p.x + 14} y={p.y + 19} fill="#526075" fontSize="11" fontWeight="600">
                        {types[node.type]}
                        {node.version ? ` · v${node.version}` : ''}
                      </text>
                      <text x={p.x + 14} y={p.y + 39} fill="#0F172A" fontSize="12" fontWeight="600">
                        {node.label.length > 26 ? `${node.label.slice(0, 25)}…` : node.label}
                      </text>
                      <text x={p.x + 14} y={p.y + 57} fill="#526075" fontSize="11">
                        {node.status ? statusLabel[node.status] || node.status : ''}
                        {node.due_date ? ` · ${dateOnly(node.due_date)}` : ''}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            <details className="wf-details" open>
              <summary>Danh sách nút — thao tác bằng bàn phím hoặc màn hình nhỏ</summary>
              <div className="wf-node-list">
                {nodes.map(node => (
                  <button
                    key={node.id}
                    type="button"
                    className="button secondary small"
                    onClick={() => open(node)}
                  >
                    {types[node.type]} · {node.label}
                  </button>
                ))}
              </div>
            </details>

            {!nodes.length && (
              <div className="empty-small">
                Chưa có công việc hoặc quan hệ để vẽ. Tạo việc thủ công hay ghi nhận nguồn trước.
              </div>
            )}

            {chosen && chosen.type !== 'task' && (
              <div className="info-note">
                {types[chosen.type]}: {chosen.label}.{' '}
                {chosen.status ? statusLabel[chosen.status] || chosen.status : ''} Quan hệ được máy
                chủ cung cấp; không suy ra danh tính hay cam kết ngoài dữ liệu.
              </div>
            )}
          </section>

          <div className="wf-analysis-grid">
            <section className="panel wf-section">
              <div className="section-title">
                <h2>Nên làm tiếp theo</h2>
                <span className="tag mint">{graph.analysis.ready_task_ids.length} việc sẵn sàng</span>
              </div>
              <p className="small-text muted">
                Thứ tự và lý do từ bộ phân tích phụ thuộc, không phải cam kết AI đã thực hiện việc.
              </p>
              <ol className="wf-order-list">
                {graph.analysis.recommended_order.map(item => (
                  <li key={item.task_id}>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => setTaskId(item.task_id)}
                    >
                      {name(item.task_id)}
                      <Icon name="arrow" size={13} />
                    </button>
                    <ul className="wf-order-reasons">
                      {item.reasons.map((reason, index) => (
                        <li key={index}>{reasonLabel[reason] || 'Cần xem thêm điều kiện công việc'}</li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ol>
              {!graph.analysis.recommended_order.length && (
                <p className="empty-small">Chưa có thứ tự được xác định.</p>
              )}
            </section>

            <section className="panel wf-section">
              <div className="section-title">
                <h2>Điều đang chặn tiến độ</h2>
                <span className="tag neutral">{graph.analysis.blocked_task_ids.length} công việc</span>
              </div>
              {graph.analysis.blocker_chains.map((chain, index) => (
                <article className="wf-blocker-item" key={`${chain.task_id}-${index}`}>
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => setTaskId(chain.task_id)}
                  >
                    {name(chain.task_id)}
                  </button>
                  <p>{chain.chain.map(name).join(' · chờ · ')}</p>
                  <p>{reasonLabel[chain.reason] || 'Cần xem xét nguyên nhân chờ'}</p>
                </article>
              ))}
              {!graph.analysis.blocker_chains.length && (
                <div className="empty-small">
                  Chưa ghi nhận chuỗi phụ thuộc gây chặn. Không đồng nghĩa mọi việc đã sẵn sàng.
                </div>
              )}
              <div className="info-note">
                Chưa có người phụ trách / hạn:{' '}
                {projectTasks.filter(task => !task.owner_id || !task.due_date).length} việc. Không
                tự đoán thông tin thiếu.
              </div>
            </section>
          </div>

          {(graph.analysis.cycles.length > 0 ||
            graph.analysis.conflicts.length > 0 ||
            graph.analysis.orphan_task_ids.length > 0) && (
            <section className="info-note" style={{ marginTop: 20 }}>
              <strong>Cần kiểm tra dữ liệu</strong>
              <p>
                {graph.analysis.cycles.length} chu trình · {graph.analysis.conflicts.length} xung
                đột · {graph.analysis.orphan_task_ids.length} công việc chưa liên kết.
              </p>
              {graph.analysis.orphan_task_ids.map(id => (
                <button
                  type="button"
                  key={id}
                  className="link-button"
                  style={{ display: 'flex', marginTop: 8 }}
                  onClick={() => setTaskId(id)}
                >
                  {name(id)}
                </button>
              ))}
            </section>
          )}
        </>
      )}

      {taskId && <TaskDetail id={taskId} close={close} />}
    </div>
  );
}

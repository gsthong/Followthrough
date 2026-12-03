'use client';
import { useCallback, useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { EvidenceCard, TaskDetail } from '@/components/task-detail';
import {
  api,
  json,
  isDemoSession,
  dateOnly,
  fieldLabel,
  operationLabel,
  statusLabel,
  type Proposal,
  type Task,
} from '@/lib/api';

const reasonLabel: Record<string, string> = {
  CONFLICT: 'Đổi hạn / người phụ trách (cần xác nhận)',
  MANUAL_LOCK: 'Chạm trường đã khóa tay',
  DESTRUCTIVE: 'Thao tác đóng / hủy / mở lại',
  AMBIGUOUS_TARGET: 'Nhiều công việc trùng ngữ cảnh',
  MISSING_CRITICAL_FIELD: 'Thiếu người nhận hoặc thời hạn rõ ràng',
  DEPENDENCY: 'Đề xuất phụ thuộc công việc',
  POLICY_OBSERVE: 'Chế độ Quan sát (duyệt mọi bước)',
  POLICY_BALANCED_CREATE: 'Chế độ Cân bằng (duyệt việc mới)',
  EXACT_SOURCE_GROUNDING: 'Khớp trích dẫn nguyên văn',
  MODEL_PROPOSAL: 'Đề xuất từ AI trực tiếp',
  DEMO_FIXTURE: 'Kịch bản mẫu DEMO_FIXTURE',
  SOURCE_REMOVED: 'Nguồn gốc đã bị gỡ',
};

export default function Inbox() {
  const hub = useHub();
  const [filter, setFilter] = useState('pending');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [editing, setEditing] = useState('');
  const [editTitle, setEditTitle] = useState('');
  const [editOwner, setEditOwner] = useState('');
  const [editDue, setEditDue] = useState('');
  const [taskId, setTaskId] = useState<string | null>(null);
  const close = useCallback(() => setTaskId(null), []);

  const proposals = hub.proposals.filter(proposal => filter === 'all' || proposal.status === filter);
  const pendingProposals = hub.proposals.filter(proposal => proposal.status === 'pending');

  const display = (key: string, value: unknown) =>
    value === null || value === undefined || value === ''
      ? 'Chưa xác định'
      : key === 'due_date'
        ? dateOnly(String(value))
        : key === 'owner_id'
          ? hub.people.find(person => person.id === value)?.display_name || 'Chưa xác định'
          : key === 'status'
            ? statusLabel[String(value)] || String(value)
            : typeof value === 'object'
              ? JSON.stringify(value)
              : String(value);

  const review = async (proposal: Proposal, accept: boolean) => {
    setBusy(proposal.id);
    setError('');
    try {
      const options = accept
        ? json(
            editing === proposal.id
              ? {
                  patch: {
                    ...proposal.patch,
                    title: editTitle,
                    owner_id: editOwner || null,
                    due_date: editDue || null,
                  },
                }
              : {},
          )
        : { method: 'POST' };
      const response = await api<{ task?: Task | null }>(
        `/v1/proposals/${proposal.id}/${accept ? 'accept' : 'reject'}`,
        options,
      );
      await hub.refresh();
      setEditing('');
      hub.notify(
        accept
          ? 'Đã duyệt đề xuất; trạng thái được lấy lại từ máy chủ.'
          : 'Đã bỏ qua đề xuất, không tạo thay đổi mới.',
      );
      if (response?.task) setTaskId(response.task.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  };

  const quickClarify = async (proposal: Proposal, extraPatch: Record<string, unknown>) => {
    setBusy(proposal.id);
    setError('');
    try {
      const response = await api<{ task?: Task | null }>(
        `/v1/proposals/${proposal.id}/accept`,
        json({ patch: { ...proposal.patch, ...extraPatch } }),
      );
      await hub.refresh();
      setEditing('');
      hub.notify('Đã làm rõ và duyệt đề xuất 1 chạm.');
      if (response?.task) setTaskId(response.task.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  };

  const approveAll = async () => {
    if (!pendingProposals.length || busy) return;
    setBusy('batch');
    setError('');
    try {
      for (const item of pendingProposals) {
        await api(`/v1/proposals/${item.id}/accept`, json({}));
      }
      await hub.refresh();
      hub.notify(`Đã duyệt nhanh ${pendingProposals.length} đề xuất vào sổ cái công việc.`);
    } catch (err) {
      await hub.refresh().catch(() => {});
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  };

  return (
    <div className="page inbox-page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Hàng đợi đối chiếu trước khi ghi sổ</div>
          <h1>Inbox AI</h1>
          <p>Xem vùng thay đổi, đối chiếu trích dẫn nguyên văn, rồi mới xác nhận.</p>
        </div>
        <div className="inbox-heading-tag">
          <Icon name="inbox" size={17} />
          <strong>{pendingProposals.length}</strong>
          <span>đề xuất cần xem</span>
        </div>
      </div>

      <div className="inbox-notice">
        <Icon name="source" size={17} />
        <p>
          {isDemoSession(hub.session) ? (
            <>
              Đề xuất chưa phải thay đổi đã thực hiện. Dữ liệu mẫu dùng <strong>DEMO_FIXTURE</strong>,
              không phải kết quả từ AI, Slack hay Trello trực tiếp.
            </>
          ) : (
            'Đề xuất chưa phải thay đổi đã thực hiện. Hãy đối chiếu nguồn gốc và vùng thay đổi trước khi duyệt vào sổ cái công việc.'
          )}
        </p>
      </div>

      <div className="inbox-toolbar">
        <div className="view-switch">
          {[
            ['pending', 'Cần duyệt'],
            ['accepted', 'Đã duyệt'],
            ['rejected', 'Đã bỏ qua'],
            ['all', 'Tất cả'],
          ].map(([value, name]) => (
            <button
              type="button"
              key={value}
              className={filter === value ? 'active' : ''}
              onClick={() => setFilter(value)}
            >
              {name}
            </button>
          ))}
        </div>
        <div className="inbox-toolbar-right">
          {pendingProposals.length > 1 && (
            <button
              type="button"
              className="button secondary small"
              disabled={!!busy}
              onClick={() => {
                void approveAll();
              }}
            >
              <Icon name="check" size={14} />
              {busy === 'batch'
                ? 'Đang duyệt hàng loạt…'
                : `Duyệt nhanh tất cả (${pendingProposals.length})`}
            </button>
          )}
          <span>{proposals.length} đề xuất</span>
        </div>
      </div>

      {error && (
        <div className="error-box" role="alert">
          {error}
          <button type="button" onClick={() => hub.refresh().catch(() => {})}>
            Tải lại dữ liệu để xử lý xung đột
          </button>
        </div>
      )}

      <div className="proposal-list">
        {proposals.map(proposal => {
          const target = hub.tasks.find(task => task.id === proposal.target_id);
          const proven = proposal.evidence.length > 0 && !proposal.evidence[0].unavailable;
          const opClass =
            proposal.operation === 'CREATE'
              ? 'op-create'
              : proposal.operation === 'COMPLETE'
                ? 'op-complete'
                : proposal.operation === 'ASK_CLARIFICATION'
                  ? 'op-clarify'
                  : 'op-update';

          return (
            <article className={`proposal-card ${opClass}`} key={proposal.id}>
              <div className="proposal-heading">
                <span className={`proposal-symbol ${proposal.operation === 'CREATE' ? 'create' : 'update'}`}>
                  <Icon name={proposal.operation === 'CREATE' ? 'plus' : 'source'} size={18} />
                </span>
                <div>
                  <div className="proposal-type">
                    <span>{operationLabel[proposal.operation] || 'Đề xuất cần kiểm tra'}</span>
                    <span className={`status-badge ${proposal.status}`}>
                      {statusLabel[proposal.status] || proposal.status}
                    </span>
                  </div>
                  <h2>{proposal.title}</h2>
                </div>
                {target && (
                  <button type="button" className="link-button" onClick={() => setTaskId(target.id)}>
                    Xem công việc chính <Icon name="arrow" size={13} />
                  </button>
                )}
              </div>

              <div className="evidence-gate-strip" aria-label="Chuỗi kiểm chứng 5 bước">
                <span className="gate-step pass">1. READ · Đã lưu nguồn</span>
                <span className={`gate-step ${proven ? 'pass' : 'warn'}`}>
                  2. PROVE ·{' '}
                  {proven
                    ? `Khớp ký tự [${proposal.evidence[0].char_start}..${proposal.evidence[0].char_end}]`
                    : 'Chờ bằng chứng'}
                </span>
                <span className="gate-step pass">
                  3. ACT · {operationLabel[proposal.operation] || proposal.operation}
                </span>
                <span className={`gate-step ${proposal.status === 'pending' ? 'hold' : 'pass'}`}>
                  4. VERIFY ·{' '}
                  {proposal.status === 'pending' ? 'Đóng băng xung đột' : 'Đã kiểm tra'}
                </span>
                <span
                  className={`gate-step ${
                    proposal.status === 'accepted'
                      ? 'pass'
                      : proposal.status === 'rejected'
                        ? 'muted'
                        : 'hold'
                  }`}
                >
                  5. WRITE ·{' '}
                  {proposal.status === 'accepted'
                    ? 'Đã ghi sổ cái'
                    : proposal.status === 'rejected'
                      ? 'Đã từ chối'
                      : 'Chờ bạn duyệt'}
                </span>
              </div>

              <div className="proposal-grid">
                <div className="proposal-content">
                  <h3>Thay đổi được đề xuất</h3>
                  {proposal.reason_codes.length > 0 && (
                    <div className="reason-chips">
                      {proposal.reason_codes.map(code => (
                        <span className="tag neutral" key={code}>
                          {reasonLabel[code] || code}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="proposal-diff">
                    {Object.entries(proposal.patch).map(([key, value]) => {
                      const locked = Boolean(target?.manual_locks?.includes(key));
                      return (
                        <div className="field-diff" key={key}>
                          <span>
                            {fieldLabel[key] || key}
                            {locked && <em className="lock-pill">Khóa thủ công</em>}
                          </span>
                          <div>
                            {target && (
                              <>
                                <del>{display(key, (target as unknown as Record<string, unknown>)[key])}</del>
                                <Icon name="arrow" size={14} />
                              </>
                            )}
                            <strong>{display(key, value)}</strong>
                          </div>
                        </div>
                      );
                    })}
                    {!Object.keys(proposal.patch).length && (
                      <p>Không có trường dữ liệu thay đổi. Hãy kiểm tra nguồn và ngữ cảnh trước khi xử lý.</p>
                    )}
                  </div>

                  {proposal.uncertainties.length > 0 && (
                    <div className="uncertainty-note">
                      <strong>Điều cần làm rõ</strong>
                      <ul>
                        {proposal.uncertainties.map((item, index) => (
                          <li key={index}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {proposal.status === 'pending' &&
                    ((proposal.clarification_options?.due_date_options?.length || 0) > 0 ||
                      (proposal.clarification_options?.owner_candidates?.length || 0) > 0 ||
                      (proposal.operation === 'CREATE' &&
                        !proposal.patch.owner_id &&
                        hub.people.length > 0)) && (
                      <div className="clarify-box">
                        {(proposal.clarification_options?.due_date_options?.length || 0) > 0 && (
                          <div className="clarify-bar">
                            <span>Chọn nhanh thời hạn:</span>
                            {proposal.clarification_options!.due_date_options!.map(opt => (
                              <button
                                key={opt.due_date}
                                type="button"
                                className="clarify-chip"
                                disabled={!!busy}
                                onClick={() => {
                                  void quickClarify(proposal, { due_date: opt.due_date });
                                }}
                              >
                                {opt.label}
                              </button>
                            ))}
                          </div>
                        )}
                        {((proposal.clarification_options?.owner_candidates?.length || 0) > 0 ||
                          (proposal.operation === 'CREATE' &&
                            !proposal.patch.owner_id &&
                            hub.people.length > 0)) && (
                          <div className="clarify-bar">
                            <span>Chọn nhanh người phụ trách:</span>
                            {(proposal.clarification_options?.owner_candidates?.length
                              ? proposal.clarification_options.owner_candidates
                              : hub.people.slice(0, 5)
                            ).map(person => (
                              <button
                                key={person.id}
                                type="button"
                                className="clarify-chip"
                                disabled={!!busy}
                                onClick={() => {
                                  void quickClarify(proposal, { owner_id: person.id });
                                }}
                              >
                                {person.display_name}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                  {target && (
                    <small className="proposal-target">
                      Cùng công việc {target.id.slice(0, 8)} · Phiên bản đề xuất {proposal.expected_version}
                    </small>
                  )}
                </div>

                <div className="proposal-evidence">
                  <h3>Nguồn nói gì?</h3>
                  {proposal.evidence.map(evidence => (
                    <EvidenceCard key={evidence.id} evidence={evidence} />
                  ))}
                  {!proposal.evidence.length && (
                    <p className="muted small-text">
                      Chưa có trích dẫn để đối chiếu. Không nên coi đây là thông tin đã được xác minh.
                    </p>
                  )}
                </div>
              </div>

              {editing === proposal.id && (
                <div className="proposal-edit">
                  <h3>Sửa trước khi duyệt</h3>
                  <label>
                    Tên công việc
                    <input
                      value={editTitle}
                      disabled={!!busy}
                      onChange={event => setEditTitle(event.target.value)}
                      maxLength={300}
                    />
                  </label>
                  <div className="form-two">
                    <label>
                      Người phụ trách
                      <select
                        value={editOwner}
                        disabled={!!busy}
                        onChange={event => setEditOwner(event.target.value)}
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
                        value={editDue}
                        disabled={!!busy}
                        onChange={event => setEditDue(event.target.value)}
                      />
                    </label>
                  </div>
                </div>
              )}

              {proposal.status === 'pending' && (
                <div className="proposal-actions">
                  <span>Chỉ duyệt sau khi bạn đã đối chiếu nguồn.</span>
                  <button
                    type="button"
                    className="button ghost small"
                    disabled={!!busy}
                    onClick={() => review(proposal, false)}
                  >
                    Bỏ qua
                  </button>
                  <button
                    type="button"
                    className="button secondary small"
                    disabled={!!busy}
                    onClick={() => {
                      setEditing(editing === proposal.id ? '' : proposal.id);
                      setEditTitle(String(proposal.patch.title || proposal.title));
                      setEditOwner(String(proposal.patch.owner_id || target?.owner_id || ''));
                      setEditDue(String(proposal.patch.due_date || target?.due_date || ''));
                    }}
                  >
                    Sửa đề xuất
                  </button>
                  <button
                    type="button"
                    className="button primary small"
                    disabled={!!busy}
                    onClick={() => review(proposal, true)}
                  >
                    <Icon name="check" size={15} />
                    {busy === proposal.id ? 'Đang xử lý…' : 'Duyệt thay đổi'}
                  </button>
                </div>
              )}
            </article>
          );
        })}

        {!proposals.length && (
          <div className="large-empty">
            <span className="empty-illustration">
              <Icon name="inbox" size={28} />
            </span>
            <h2>
              {filter === 'pending'
                ? 'Không có quyết định nào bị bỏ quên.'
                : 'Chưa có đề xuất ở trạng thái này.'}
            </h2>
            <p>
              Khi có thay đổi cần xác nhận, bạn sẽ thấy nội dung nguồn, trường cũ và trường mới ngay
              tại đây.
            </p>
          </div>
        )}
      </div>

      {taskId && <TaskDetail id={taskId} close={close} />}
    </div>
  );
}

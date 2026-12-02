'use client';
import { useEffect, useState } from 'react';
import { api, dateOnly, type CoordinationData } from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';

const reasonText: Record<string, string> = {
  NEEDS_OWNER: 'Thiếu người nhận',
  NEEDS_DUE: 'Thiếu hạn',
  OVERDUE: 'Quá hạn',
  BLOCKED: 'Đang bị chặn',
  DEADLINE_DRIFT: 'Dời hạn >=2 lần',
};

export function CoordinationPanel({ onOpenTask }: { onOpenTask: (taskId: string) => void }) {
  const hub = useHub();
  const [data, setData] = useState<CoordinationData | null>(null);
  const [tab, setTab] = useState<'all' | 'drifting' | 'overdue' | 'blocked' | 'needs_owner'>('all');
  const projectId = hub.session?.project.id;

  useEffect(() => {
    if (!hub.session || !projectId) { setData(null); return; }
    let active = true;
    api<CoordinationData>(`/v1/projects/${projectId}/coordination`)
      .then(value => {
        if (active && value && Array.isArray(value.followup_drafts)) setData(value);
      })
      .catch(() => { if (active) setData(null); });
    return () => { active = false; };
  }, [hub.session?.workspace.id, projectId, hub.tasks.length, hub.proposals.length]);

  if (!data) return null;

  const totalRisks =
    data.drifting.length +
    data.overdue.length +
    data.blocked.length +
    data.needs_owner.length +
    data.needs_due.length;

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

  return (
    <section className="coordination-panel panel" aria-label="Điều phối rủi ro và nhắc việc">
      <div className="section-title">
        <h2><span className="section-dot" />Rủi ro thực thi &amp; Bản nháp nhắc việc</h2>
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
          <strong>Có {data.review_queue.filter(i => i.conflicts.length > 0).length} đề xuất xung đột trường dữ liệu</strong> chờ đối chiếu trong Inbox AI.
        </div>
      )}

      {filteredDrafts.length > 0 ? (
        <div className="draft-list">
          {filteredDrafts.slice(0, 4).map(item => (
            <article className="draft-card" key={item.task_id}>
              <div className="draft-head">
                <div className="draft-tags">
                  <span className="tag neutral">BẢN NHÁP · CHƯA GỬI</span>
                  {item.reasons.map(r => (
                    <span className="tag lilac" key={r}>{reasonText[r] || r}</span>
                  ))}
                </div>
                <div className="draft-actions">
                  <button type="button" className="link-button" onClick={() => onOpenTask(item.task_id)}>
                    Mở việc <Icon name="arrow" size={12} />
                  </button>
                  <button type="button" className="button secondary small" onClick={() => { void copyDraft(item.draft); }}>
                    <Icon name="source" size={13} />Sao chép nháp
                  </button>
                </div>
              </div>
              <p className="draft-body">{item.draft}</p>
              <small className="muted">
                Phụ trách: {item.owner_name || 'Chưa gán'} · Hạn: {dateOnly(item.due_date)}
              </small>
            </article>
          ))}
        </div>
      ) : (
        <div className="empty-small">
          Chưa có bản nháp nhắc việc nào thuộc nhóm đã lọc.
        </div>
      )}
      <p className="small-text muted coord-notice">{data.notice}</p>
    </section>
  );
}

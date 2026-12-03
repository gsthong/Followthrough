'use client';
import Link from 'next/link';
import { useHub } from '@/components/workspace';
import { EvidenceCard } from '@/components/task-detail';
import { Icon } from '@/components/icons';
import { dateTime } from '@/lib/api';

export default function Decisions() {
  const hub = useHub();

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Giữ lại lý do, không chỉ kết quả</div>
          <h1>Quyết định</h1>
          <p>Điều đã thống nhất và nguồn làm cơ sở — tách biệt với đề xuất chưa duyệt.</p>
        </div>
        <Link href="/capture" className="button secondary">
          <Icon name="plus" size={16} />
          Ghi nhận từ biên bản họp
        </Link>
      </div>

      <div className="decision-list">
        {hub.decisions.map(decision => (
          <article className="decision-card panel" key={decision.id}>
            <div className="decision-top">
              <span className="tag mint">Đã đối chiếu bằng chứng nguyên văn</span>
              <h2>{decision.statement}</h2>
              <small>
                {dateTime(decision.created_at)} · {decision.evidence.length} trích dẫn nguồn
              </small>
            </div>
            {decision.evidence.map(evidence => (
              <EvidenceCard key={evidence.id} evidence={evidence} />
            ))}
          </article>
        ))}

        {!hub.decisions.length && (
          <div className="large-empty">
            <span className="empty-illustration">
              <Icon name="decisions" size={28} />
            </span>
            <h2>Chưa có quyết định được ghi nhận.</h2>
            <p>
              Không suy diễn quyết định từ một gợi ý. Khi biên bản họp hoặc hội thoại có quyết định
              kèm bằng chứng nguyên văn, hệ thống sẽ tự động lưu và hiển thị tại đây.
            </p>
            <Link href="/capture" className="button primary">
              Chạy kịch bản hoặc nhập biên bản <Icon name="arrow" size={15} />
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}

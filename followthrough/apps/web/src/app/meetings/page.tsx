'use client';
import Link from 'next/link';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { avatarTone, dateTime, isDemoSession, statusLabel, type SourceItem } from '@/lib/api';

function renderMeetingHighlight(source: SourceItem) {
  const ev = source.evidence[0];
  if (!ev) return <span>{source.text}</span>;
  const points = Array.from(source.text);
  let start = ev.char_start,
    end = ev.char_end;
  if (
    start < 0 ||
    end <= start ||
    end > points.length ||
    points.slice(start, end).join('') !== ev.quote
  ) {
    const index = source.text.indexOf(ev.quote);
    if (!ev.quote || index < 0 || source.text.indexOf(ev.quote, index + ev.quote.length) >= 0)
      return <span>{source.text}</span>;
    start = Array.from(source.text.slice(0, index)).length;
    end = start + Array.from(ev.quote).length;
  }
  return (
    <>
      <span>{points.slice(0, start).join('')}</span>
      <mark className="quote-highlight">{points.slice(start, end).join('')}</mark>
      <span>{points.slice(end).join('')}</span>
    </>
  );
}

export default function Meetings() {
  const hub = useHub();
  const meetingSources = hub.sources.filter(item => item.provider === 'meeting');

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Biên bản họp &amp; trích dẫn cam kết</div>
          <h1>Cuộc họp</h1>
          <p>Ghi nhận điều đã chốt từ biên bản hoặc bản ghi âm, không suy diễn người nói.</p>
        </div>
        <Link href="/capture" className="button primary">
          <Icon name="plus" size={16} />
          Nhập biên bản
        </Link>
      </div>

      <section className="meeting-intro panel">
        <span className="tag indigo">Biên bản chủ động chia sẻ</span>
        <h2>Họp xong không có nghĩa cam kết đã được theo dõi.</h2>
        <p>
          Dán hoặc tải TXT, MD, VTT, SRT. Kiểm tra văn bản, chọn người gửi nếu đã biết, rồi gửi để
          xử lý. Công việc mới hay cập nhật đều liên kết về cùng mã định danh.
        </p>
        <Link href="/capture" className="button secondary">
          Ghi nhận nội dung cuộc họp <Icon name="arrow" size={16} />
        </Link>
      </section>

      <section className="conversation-stream panel">
        <div className="panel-heading">
          <span className="section-number">{meetingSources.length}</span>
          <div>
            <h2>Sổ lưu trữ biên bản cuộc họp ({meetingSources.length})</h2>
            <p>
              Toàn bộ biên bản họp đã nhập trong không gian hiện tại, kèm vùng trích dẫn nguyên văn
              và liên kết tới công việc / quyết định.
            </p>
          </div>
        </div>

        {meetingSources.length > 0 ? (
          <div className="stream-list">
            {meetingSources.map(item => (
              <article className="stream-item" key={item.id}>
                <div className="stream-item-head">
                  <div className="stream-speaker">
                    <span className={`avatar ${avatarTone(item.actor_name)}`}>{(item.actor_name || 'H').slice(0, 1)}</span>
                    <strong>{item.actor_name || 'Biên bản cuộc họp'}</strong>
                    <span className="tag neutral">Biên bản họp</span>
                    {item.fixture_mode && <span className="tag indigo">DEMO_FIXTURE</span>}
                  </div>
                  <div className="stream-meta">
                    <span>{dateTime(item.occurred_at)}</span>
                    <code>#{item.id.slice(0, 8)}</code>
                    <a
                      className="button secondary small"
                      href={`/api/v1/sources/${encodeURIComponent(item.id)}/minutes.md`}
                      download={`bien-ban-${item.id.slice(0, 8)}.md`}
                    >
                      Tải bản chốt (.md)
                    </a>
                    {item.job && (
                      <span
                        className={`status-badge ${
                          item.job.state === 'succeeded' ? 'done' : 'pending'
                        }`}
                      >
                        {statusLabel[item.job.state] || item.job.state}
                      </span>
                    )}
                  </div>
                </div>
                <div className="stream-item-body">{renderMeetingHighlight(item)}</div>
                <div className="stream-item-foot">
                  <span>
                    {item.evidence.length > 0
                      ? `Đã trích xuất ${item.evidence.length} bằng chứng nguyên văn [${item.evidence[0].char_start}..${item.evidence[0].char_end}]`
                      : 'Đã lưu biên bản gốc'}
                  </span>
                  <div className="stream-links">
                    <Link href="/tasks">
                      Xem công việc <Icon name="arrow" size={12} />
                    </Link>
                    <Link href="/decisions">
                      Xem quyết định <Icon name="arrow" size={12} />
                    </Link>
                  </div>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="empty-small">
            Chưa có biên bản cuộc họp nào được lưu. Hãy bấm “Nhập biên bản” hoặc chạy kịch bản mẫu ở
            trang Ghi nhận để xem biên bản họp xuất hiện tại đây.
          </div>
        )}
      </section>

      <div className="capability-grid">
        {[
          [
            'Biên bản văn bản',
            'Khả dụng',
            'Tải tệp hoặc dán nội dung. Nguồn và trích dẫn được lưu cùng công việc.',
          ],
          [
            'Phiên âm âm thanh (ASR)',
            'Theo cấu hình máy chủ',
            'Tải tệp âm thanh hoặc ghi mic khi được đồng ý; bản chép lời luôn hiển thị để bạn sửa trước khi tạo việc.',
          ],
          [
            'Đọc giọng nói trình duyệt (vi-VN)',
            'Khả dụng',
            'Chép lời tiếng Việt trực tiếp qua Web Speech API trên trình duyệt để bạn kiểm tra trước khi gửi.',
          ],
          [
            'Đồng bộ Google Meet',
            'Chưa triển khai',
            'Chưa có OAuth hoặc quyền lấy bản chép lời tự động. Nhập văn bản hoặc tệp VTT/SRT là lựa chọn hiện tại.',
          ],
        ].map(([title, status, description]) => (
          <article className="capability-card panel" key={title}>
            <div className="capability-card-head">
              <h3>{title}</h3>
              <span
                className={`tag ${
                  status === 'Khả dụng'
                    ? 'mint'
                    : status === 'Theo cấu hình máy chủ'
                      ? 'indigo'
                      : 'neutral'
                }`}
              >
                {status}
              </span>
            </div>
            <p>{description}</p>
          </article>
        ))}
      </div>

      {isDemoSession(hub.session) && (
        <section className="meeting-sample panel">
          <div className="section-title">
            <h2>Thử bằng dữ liệu giả lập</h2>
            <span className="tag neutral">DEMO_FIXTURE</span>
          </div>
          <p>
            {hub.scenarios.find(item => item.steps.some(step => step.source_type === 'meeting'))
              ?.description ||
              'Kịch bản cố định minh họa việc tạo cam kết từ cuộc họp rồi cập nhật cùng ID qua hội thoại.'}
          </p>
          <Link href="/capture" className="link-button">
            Chọn kịch bản mẫu và xem nguồn <Icon name="arrow" size={14} />
          </Link>
        </section>
      )}
    </div>
  );
}

'use client';
import { useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { api, json, statusLabel } from '@/lib/api';

export default function Integrations() {
  const hub = useHub();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const connectCalendar = async () => {
    if (!hub.session || busy) return;
    if (
      !confirm(
        'Cho phép đồng bộ task của project hiện tại vào lịch Google riêng đã cấu hình? Không tự thêm khách mời.',
      )
    )
      return;
    setBusy(true);
    setError('');
    try {
      const result = await api<{ authorization_url: string }>(
        '/v1/integrations/google-calendar/oauth/start',
        json({ project_id: hub.session.project.id, consent_to_process: true }),
      );
      const url = new URL(result.authorization_url);
      if (url.protocol !== 'https:' || url.hostname !== 'accounts.google.com')
        throw new Error('Địa chỉ cấp quyền không hợp lệ.');
      location.assign(url.href);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const check = async () => {
    setBusy(true);
    setError('');
    try {
      await hub.refresh();
      hub.notify('Đã lấy trạng thái từ máy chủ. Không tự đánh dấu kết nối.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Kết nối thật · Trạng thái từ máy chủ</div>
          <h1>Nơi hội thoại gặp công việc.</h1>
          <p>Một công việc chính trên nhiều nguồn. Chỉ hoạt động với quyền đã cấp và kết nối được xác minh.</p>
        </div>
        <div className="heading-actions">
          {hub.session?.person.role === 'admin' && !hub.session.synthetic && (
            <button type="button" className="button primary" disabled={busy} onClick={connectCalendar}>
              Kết nối Google Calendar
            </button>
          )}
          <button type="button" className="button secondary" disabled={busy} onClick={check}>
            <Icon name="integrations" size={16} />
            Kiểm tra trạng thái
          </button>
        </div>
      </div>

      {error && (
        <div className="error-box" role="alert">
          {error}
        </div>
      )}

      <div className="info-note">
        Kết nối Slack Socket Mode do quản trị viên vận hành bật phía máy chủ (cần mã cấp quyền vận
        hành, không nhập trên trình duyệt). Xem hướng dẫn <code>SLACK_FIRST_SETUP.md</code>.
      </div>

      <div className="integration-grid">
        {hub.integrations.map(integration => (
          <article className="integration-card panel" key={integration.provider}>
            <div className="integration-top">
              <span className={`provider-logo ${integration.provider}`}>
                {integration.provider === 'slack' ? '#' : integration.provider === 'trello' ? 'T' : 'A'}
              </span>
              <span className={`status-badge ${integration.status}`}>
                {statusLabel[integration.status] || 'Chưa xác nhận'}
              </span>
            </div>
            <h2>
              {(
                {
                  asr: 'Phiên âm âm thanh',
                  slack: 'Slack',
                  trello: 'Trello',
                  telegram: 'Telegram',
                  discord: 'Discord',
                  google_calendar: 'Google Calendar',
                } as Record<string, string>
              )[integration.provider] || 'Kết nối chưa hỗ trợ'}
            </h2>
            <p>{integration.message}</p>
            <div className="integration-capabilities">
              <strong>Khả năng máy chủ công bố</strong>
              {integration.capabilities.length ? (
                <ul>
                  {integration.capabilities.map(capability => (
                    <li key={capability}>
                      {(
                        {
                          read_events: 'Đọc sự kiện được cấp quyền',
                          write_task: 'Ghi công việc',
                          read_status: 'Đọc trạng thái',
                          send_notification: 'Gửi thông báo phản hồi vào Thread',
                          transcribe: 'Chuyển âm thanh thành văn bản',
                          message_shortcut: 'Ghi nhận qua lối tắt tin nhắn',
                        } as Record<string, string>
                      )[capability] || capability}
                    </li>
                  ))}
                </ul>
              ) : (
                <span>Chưa có khả năng được kích hoạt</span>
              )}
            </div>
            <div className="integration-footnote">
              Thiết lập thông tin xác thực phía máy chủ theo hướng dẫn vận hành. Giao diện không
              nhận khóa hay token dịch vụ.
            </div>
          </article>
        ))}
      </div>

      <section className="integration-ai panel">
        <div>
          <h2>Bộ trích xuất AI</h2>
          <span className={`tag ${hub.ready?.llm_configured ? 'mint' : 'neutral'}`}>
            {hub.ready?.llm_configured
              ? 'Đã cấu hình · Chưa xác nhận kết nối'
              : 'UNAVAILABLE · Chưa có cấu hình'}
          </span>
        </div>
        <p>
          Không có khóa: nội dung tùy ý không được xử lý bằng kết quả giả. Chế độ DEMO_FIXTURE chỉ
          nhận chính xác kịch bản đã công bố. Công việc thủ công không phụ thuộc AI.
        </p>
        <small>
          Cơ sở dữ liệu: {hub.ready?.database ? 'máy chủ xác nhận sẵn sàng' : 'chưa xác nhận'} ·
          Worker: {hub.ready?.worker || 'chưa xác nhận'}
        </small>
      </section>

      <div className="context-note">
        <Icon name="source" size={18} />
        <p>
          “Đã cấu hình” không đồng nghĩa “đã thử trực tiếp”. Không có Slack/Trello/ASR thật được
          tuyên bố chỉ từ dữ liệu mẫu. Không tự gửi thông báo hay sửa tài nguyên ngoài không gian
          này.
        </p>
      </div>
    </div>
  );
}

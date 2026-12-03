'use client';
import { useEffect, useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { api, json, isDemoSession } from '@/lib/api';

export default function Settings() {
  const hub = useHub();
  const [policy, setPolicy] = useState('observe');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const isAdmin = hub.session?.person.role === 'admin';
  const isDemo = isDemoSession(hub.session);

  useEffect(() => {
    if (hub.session) setPolicy(hub.session.workspace.automation_policy);
  }, [hub.session]);

  const save = async () => {
    setBusy(true);
    setError('');
    try {
      await api('/v1/settings', json({ automation_policy: policy }, 'PATCH'));
      await hub.refresh();
      hub.notify('Đã lưu chính sách xử lý cho không gian hiện tại.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page settings-page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Tự động hóa có giới hạn &amp; lưu giữ dữ liệu</div>
          <h1>Cài đặt không gian</h1>
          <p>Quyền xử lý, cách duyệt và dữ liệu được giữ lại.</p>
        </div>
      </div>

      <section className="settings-section panel">
        <div className="settings-section-heading">
          <Icon name="projects" size={20} />
          <div>
            <h2>Không gian hiện tại</h2>
            <p>
              {isDemo
                ? 'Phiên dùng thử riêng, không dùng chung dữ liệu với người khác.'
                : hub.session?.kind === 'public_trial'
                  ? 'Workspace nhóm không cần tài khoản; thành viên vào bằng mã mời.'
                  : hub.session?.kind === 'showcase'
                    ? 'Workspace Showcase kết nối trực tiếp Slack và Trello.'
                    : 'Không gian riêng đã xác thực bằng phiên được cấp quyền.'}
            </p>
          </div>
        </div>
        <dl className="settings-properties">
          <div>
            <dt>Tên không gian</dt>
            <dd>{hub.session?.workspace.name}</dd>
          </div>
          <div>
            <dt>Múi giờ</dt>
            <dd className="mono">{hub.session?.workspace.timezone}</dd>
          </div>
          <div>
            <dt>Loại dữ liệu</dt>
            <dd>
              {isDemo
                ? 'Giả lập và nội dung bạn chủ động nhập'
                : hub.session?.kind === 'public_trial'
                  ? 'Nội dung nhóm tự nhập qua mã mời'
                  : 'Nội dung trong không gian kết nối được cấp quyền'}
            </dd>
          </div>
        </dl>
      </section>

      <section className="settings-section panel">
        <div className="settings-section-heading">
          <Icon name="settings" size={20} />
          <div>
            <h2>Chính sách tự động hóa</h2>
            <p>Không có chế độ nào được bỏ qua kiểm tra nguồn, phiên bản hay quyền.</p>
          </div>
        </div>

        <div className="policy-options">
          {[
            [
              'observe',
              'Quan sát & đề xuất',
              'Mọi thay đổi đi vào hộp duyệt. Phù hợp khi bạn muốn kiểm tra từng bước.',
            ],
            [
              'balanced',
              'Cân bằng',
              'Có thể tự tạo cam kết rõ ràng đủ điều kiện; thay đổi chưa chắc chắn vẫn cần duyệt.',
            ],
            [
              'proactive',
              'Chủ động có giới hạn',
              'Xử lý chủ động trong cùng ràng buộc. Không tự hủy, đoán người hay bỏ qua xung đột.',
            ],
          ].map(([value, title, description]) => (
            <label className={`policy-option ${policy === value ? 'selected' : ''}`} key={value}>
              <input
                type="radio"
                name="policy"
                value={value}
                checked={policy === value}
                disabled={busy || !isAdmin}
                onChange={() => setPolicy(value)}
              />
              <div>
                <strong>{title}</strong>
                <p>{description}</p>
              </div>
            </label>
          ))}
        </div>

        {!isAdmin && (
          <p className="small-text muted" style={{ marginTop: 10 }}>
            Chỉ quản trị viên workspace có thể thay đổi chính sách tự động hóa.
          </p>
        )}

        {error && (
          <div className="error-box" role="alert">
            {error}
          </div>
        )}

        <div className="settings-save">
          <p>Không tự bật đồng bộ bên ngoài khi thay chính sách.</p>
          <button
            type="button"
            className="button primary"
            disabled={busy || !isAdmin}
            onClick={save}
          >
            {busy ? 'Đang lưu…' : 'Lưu chính sách'}
          </button>
        </div>
      </section>

      <section className="settings-section panel privacy-section">
        <div className="settings-section-heading">
          <Icon name="source" size={20} />
          <div>
            <h2>Dữ liệu và quyền riêng tư</h2>
            <p>Không hứa “không lưu gì” khi công việc và bằng chứng cần được lưu bền vững.</p>
          </div>
        </div>
        <div className="privacy-copy">
          <h3>Điều được lưu</h3>
          <p>
            Công việc, nguồn bạn gửi, trích dẫn, đề xuất và lịch sử thay đổi được lưu phía máy chủ
            trong không gian hiện tại. Không ghi văn bản riêng tư vào localStorage, sessionStorage
            hoặc IndexedDB. Cookie phiên HttpOnly không đọc được bằng JavaScript.
          </p>
          <h3>Điều có thể gửi tới bên ngoài</h3>
          <p>
            Khi cấu hình AI và bạn đồng ý xử lý, văn bản có thể được gửi tới nhà cung cấp mô hình.
            Chính sách lưu giữ của bên đó phụ thuộc cấu hình vận hành. Không có khóa AI, Slack hay
            Trello trong trình duyệt. Chưa có quyền kết nối thì không tự gửi dữ liệu ra dịch vụ đó.
          </p>
          <h3>Đăng xuất và đặt lại không giống xóa mọi dữ liệu</h3>
          <p>
            Đăng xuất thu hồi phiên, không xóa cơ sở dữ liệu. Đặt lại không gian dùng thử thay dữ
            liệu mẫu trong phạm vi phiên đó, không phải yêu cầu xóa dữ liệu ở nhà cung cấp AI. API
            hiện tại chưa có chức năng xóa tài khoản hay xuất dữ liệu; liên hệ chủ vận hành khi dùng
            nội dung nhạy cảm.
          </p>
          <h3>Ghi âm và dữ liệu cá nhân</h3>
          <p>
            Không ghi âm khi chưa có sự đồng ý phù hợp. Chỉ gửi tệp âm thanh hoặc bật mic khi dịch vụ
            ASR đã được cấu hình và bạn xác nhận đồng ý; văn bản chép lời luôn hiển thị để bạn kiểm
            tra lại. Chỉ chia sẻ nội dung bạn có quyền sử dụng. Không gửi mật khẩu, OTP, hồ sơ khách
            hàng thật hoặc dữ liệu không cần thiết.
          </p>
          <h3>Giới hạn</h3>
          <p>
            AI có thể nhận sai cam kết, người và hạn. DEMO_FIXTURE là kịch bản kiểm thử cố định,
            không đo chất lượng AI thực tế. Có thể sửa, từ chối hoặc hoàn tác thay đổi; lịch sử
            không bị âm thầm xóa.
          </p>
        </div>
      </section>
    </div>
  );
}

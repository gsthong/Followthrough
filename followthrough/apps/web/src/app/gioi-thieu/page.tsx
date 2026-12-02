'use client';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';

// Every quote below is copied from fixtures/scenarios.json (labelled DEMO_FIXTURE) or from
// docs/THREE_CORE_ACCEPTANCE.md. Capability claims follow docs/FEATURE_MATRIX.md and
// docs/PROJECT_STATE.md; nothing here is a live connector or accuracy claim.

const phrases = [
  {
    quote: 'Tài liệu API thanh toán dời hạn từ 28/11 sang 29/11, mình xác nhận nhé.',
    tag: 'Cập nhật đúng việc cũ',
    answer: 'Hạn mới được ghi vào chính công việc đã có. Hạn cũ vẫn nằm trong lịch sử, kèm câu nói làm căn cứ. Không sinh thêm một việc trùng.',
  },
  {
    quote: 'Mai làm slide báo cáo nhé, nhưng chưa chốt ai phụ trách và chưa rõ buổi báo cáo nào.',
    tag: 'Cần làm rõ',
    answer: 'Không đoán người nhận. Câu này thành một yêu cầu làm rõ để trưởng nhóm quyết, thay vì gán đại cho ai đó.',
  },
  {
    quote: 'Hay là đổi backend sang MongoDB? Mình mới nêu ý tưởng thôi, nhóm chưa chốt làm.',
    tag: 'Không tạo việc',
    answer: 'Một ý tưởng chưa phải cam kết. Không có công việc nào được tạo, không ai bị giao việc vì một câu hỏi.',
  },
  {
    quote: 'Đang bị chặn vì chờ spec từ Tuấn. Chưa có cam kết giao spec của Tuấn.',
    tag: 'Đang chờ',
    answer: 'Công việc chuyển sang “đang chờ” và ghi rõ lý do. Nhưng không tự tạo việc cho Tuấn, vì Tuấn chưa hề nhận.',
  },
];

const lifecycle = [
  { who: 'Bảo', text: 'An hoàn thiện tài liệu API thanh toán trước 28/11 nhé.', result: 'Tạo công việc', detail: 'Người phụ trách An · Hạn 28/11' },
  { who: 'Bảo', text: 'Tài liệu API thanh toán dời hạn từ 28/11 sang 29/11, mình xác nhận nhé.', result: 'Đổi hạn', detail: '28/11 → 29/11, giữ lại hạn cũ trong lịch sử' },
  { who: 'Bảo', text: 'Nhắc lại việc hoàn thiện tài liệu API thanh toán của An, vẫn giữ hạn đã thống nhất.', result: 'Gắn thêm nguồn', detail: 'Không thay đổi nội dung, thêm một bằng chứng' },
  { who: 'An', text: 'Tài liệu API thanh toán đang bị chặn vì chờ spec từ Tuấn.', result: 'Đang chờ', detail: 'Ghi lý do, không tự giao việc cho người khác' },
  { who: 'An', text: 'Đã nhận đủ spec và hoàn thiện toàn bộ tài liệu API thanh toán.', result: 'Đề xuất hoàn thành', detail: 'Người duyệt xác nhận trước khi đóng việc' },
];

const steps = [
  { icon: 'inbox', title: 'Ghi nhận', text: 'Tin nhắn Slack, Discord, Telegram, biên bản họp (.txt, .md, .vtt, .srt), file ghi âm hoặc nhập tay. Chỉ những kênh và người đã được cấp quyền mới được đọc.' },
  { icon: 'search', title: 'Đối chiếu', text: 'Câu mới được đọc cùng lịch sử của dự án để tìm đúng công việc đang được nhắc tới, ai phụ trách, hạn khi nào. Chỗ nào mơ hồ thì thành đề xuất chờ người duyệt.' },
  { icon: 'check', title: 'Cập nhật và theo dõi', text: 'Mỗi thay đổi có phiên bản, câu gốc làm bằng chứng và nút hoàn tác. Từ đó xuất biên bản, bàn giao dự án, lịch .ics, hoặc đồng bộ sang Trello khi được cho phép.' },
];

const situations = [
  { icon: 'meetings', title: 'Sau cuộc họp', text: 'Biên bản đi vào, ra danh sách ai nhận việc gì. Trưởng nhóm duyệt những chỗ chưa chắc, rồi tải biên bản sạch để gửi lại cả nhóm. Người tải file lên không tự động thành người giao việc.' },
  { icon: 'link', title: 'Khi yêu cầu đổi giữa chừng', text: 'Tin nhắn sau sửa yêu cầu, đổi người hoặc dời hạn: cùng một công việc được cập nhật, trước và sau đều xem lại được. Trường nào đã được sửa tay thì thay đổi mới phải qua duyệt.' },
  { icon: 'projects', title: 'Khi cả nhóm cùng chạy', text: 'Đồ thị cho thấy việc nào đang chờ việc nào, việc nào làm được ngay, việc nào trễ hoặc đổi hạn nhiều lần. Tin nhắc việc chỉ là bản nháp, không tự gửi cho ai.' },
];

const status = [
  {
    tone: 'mint', label: 'Đã chạy thật', note: 'Đã kiểm tra trên máy chủ và mô hình AI thật',
    items: ['Workspace nhóm không cần đăng nhập với mã mời và mã cá nhân', 'Lưu công việc, lịch sử, phiên bản và hoàn tác trên PostgreSQL', 'Trích xuất cam kết và Trợ lý Q&A bằng mô hình AI trực tiếp', 'Sửa yêu cầu “BCD” thành “TEF” vẫn giữ đúng một công việc (một ca thử cụ thể)', 'Phiên âm file ghi âm (ASR) để kiểm tra trước khi tạo việc', 'Xuất biên bản họp, bàn giao dự án và lịch .ics'],
  },
  {
    tone: 'indigo', label: 'Kết nối ngoài theo cấu hình', note: 'Hoạt động khi gắn token không gian được cấp quyền',
    items: ['Slack (Socket Mode, tự động nhận thành viên Showcase và nút Duyệt)', 'Đồng bộ thẻ Trello (tạo/cập nhật cùng một thẻ và kéo trạng thái Done)', 'Google Calendar (OAuth và outbox độc lập theo từng đích)', 'Discord bot và Telegram bot (đã kiểm thử cục bộ)'],
  },
  {
    tone: 'neutral', label: 'Chưa có', note: 'Không quảng cáo những gì chưa làm',
    items: ['Bot tự vào Google Meet', 'Đồng bộ Jira, Linear, Notion', 'Nhận diện ai đang nói trong file ghi âm', 'Số liệu đo độ chính xác trên diện rộng'],
  },
];

const principles = ['Mọi thay đổi đều có câu gốc để đối chiếu', 'Không tự gửi tin nhắn hay sửa dữ liệu bên ngoài', 'Truy cập dữ liệu được giới hạn theo quyền trong từng không gian', 'Phải đồng ý trước khi xử lý ghi âm'];

export default function Landing() {
  const hub = useHub(); const router = useRouter(); const [failed, setFailed] = useState(false);
  const start = async () => {
    setFailed(false);
    if (hub.session) { router.push('/'); return; }
    if (await hub.start()) router.push('/'); else setFailed(true);
  };
  const cta = (label: string) => <button type="button" className="button primary lp-cta" disabled={hub.loading && !hub.session} onClick={() => { void start(); }}>{label}<Icon name="arrow" size={18}/></button>;
  return <div className="lp">
    <a href="#lp-main" className="skip-link">Đến nội dung chính</a>
    <header className="lp-nav">
      <Link href="/gioi-thieu" className="wordmark"><span className="brand-mark"><span/><span/><span/></span>followthrough<span className="brand-dot">.</span></Link>
      <nav aria-label="Mục trên trang"><a href="#cach-hoat-dong">Cách hoạt động</a><a href="#tinh-huong">Tình huống</a><a href="#trang-thai">Trạng thái thật</a></nav>
      <button type="button" className="button primary small" onClick={() => { void start(); }}>Dùng thử</button>
    </header>
    <main id="lp-main">
      <section className="lp-hero">
        <div className="lp-hero-copy">
          <span className="eyebrow">TỪ HỘI THOẠI ĐẾN THỰC THI</span>
          <h1>Đã chốt trong họp, đã hứa trên chat.<br/><em>Đừng để việc trôi đi.</em></h1>
          <p className="lp-lead">FOLLOWTHROUGH đọc biên bản họp và tin nhắn nhóm, ghi lại ai nhận việc gì, hạn khi nào, kèm đúng câu nói làm bằng chứng. Khi cuộc trò chuyện thay đổi, chính công việc đó được cập nhật, không sinh bản sao.</p>
          <div className="lp-actions"><Link className="button primary lp-cta" href="/">Tạo workspace cho nhóm<Icon name="arrow" size={18}/></Link>{cta('Mở không gian dùng thử')}<a className="button secondary lp-cta" href="#vong-doi">Xem một việc qua 5 lần thay đổi</a></div>
          {failed && <p className="lp-error" role="alert">Chưa mở được không gian dùng thử. Máy chủ có thể đang tạm nghỉ, hãy thử lại sau ít phút.</p>}
          <small className="lp-fine">Không cần tài khoản · Dữ liệu mẫu được gắn nhãn · Xử lý AI/ghi âm cần sự đồng ý riêng</small>
        </div>
        <div className="lp-hero-card panel" aria-label="Ví dụ một công việc qua nhiều nguồn">
          <div className="lp-card-head"><span className="tag indigo">MỘT CÔNG VIỆC</span><span className="lp-card-id">cùng một mã định danh</span></div>
          <h3>Hoàn thiện tài liệu API thanh toán</h3>
          <div className="lp-card-meta"><span className="avatar indigo">A</span>An · hạn 29/11</div>
          <ol className="lp-mini-timeline">{lifecycle.map(item => <li key={item.result}><span className="lp-dot"/><strong>{item.result}</strong><span>{item.who}: “{item.text.length > 48 ? item.text.slice(0, 48) + '…' : item.text}”</span></li>)}</ol>
          <span className="lp-caption">KỊCH BẢN MẪU · DEMO_FIXTURE, KHÔNG PHẢI KẾT QUẢ AI TRỰC TIẾP</span>
        </div>
      </section>

      <section className="lp-section">
        <div className="lp-section-head"><span className="eyebrow">VẤN ĐỀ</span><h2>Những câu nói quen thuộc làm việc bị trôi.</h2><p>Mỗi nhóm đều có những câu như thế này trong một ngày. Đây là cách FOLLOWTHROUGH xử lý từng câu.</p></div>
        <div className="lp-phrases">{phrases.map(item => <article key={item.tag} className="lp-phrase panel"><p className="lp-quote">“{item.quote}”</p><span className="tag mint">{item.tag}</span><p>{item.answer}</p></article>)}</div>
      </section>

      <section className="lp-section" id="cach-hoat-dong">
        <div className="lp-section-head"><span className="eyebrow">CÁCH HOẠT ĐỘNG</span><h2>Ba bước, một nguồn sự thật.</h2><p>Dù việc được nhắc ở Slack, trong cuộc họp hay qua Telegram, tất cả trỏ về cùng một công việc.</p></div>
        <ol className="lp-steps">{steps.map((step, index) => <li key={step.title} className="panel"><span className="lp-step-no">Bước {index + 1}</span><span className="metric-icon lp-step-icon"><Icon name={step.icon}/></span><h3>{step.title}</h3><p>{step.text}</p></li>)}</ol>
      </section>

      <section className="lp-section" id="vong-doi">
        <div className="lp-section-head"><span className="eyebrow">XEM TRƯỚC</span><h2>Một công việc, năm lần thay đổi, vẫn là một.</h2><p>Kịch bản mẫu có sẵn trong bản dùng thử. Năm câu nói đến từ nhiều thời điểm, kết quả là một công việc với năm dấu mốc trong lịch sử.</p></div>
        <ol className="lp-lifecycle panel">{lifecycle.map((item, index) => <li key={item.result}><span className="lp-life-no">{index + 1}</span><div className="lp-life-body"><p className="lp-quote"><strong>{item.who}:</strong> “{item.text}”</p><div className="lp-life-result"><span className="tag indigo">{item.result}</span><span>{item.detail}</span></div></div></li>)}</ol>
        <p className="lp-note">Đây là dữ liệu mẫu chạy qua đúng cơ sở dữ liệu và quy trình thật, được gắn nhãn DEMO_FIXTURE. Với AI thật, một ca sửa yêu cầu từ “BCD” sang “TEF” đã được kiểm tra giữ nguyên một công việc. Đó là một ca thử, không phải số đo độ chính xác.</p>
      </section>

      <section className="lp-section" id="tinh-huong">
        <div className="lp-section-head"><span className="eyebrow">TÌNH HUỐNG</span><h2>Ba lúc nhóm cần nó nhất.</h2></div>
        <div className="lp-situations">{situations.map(item => <article key={item.title} className="panel"><span className="metric-icon lp-step-icon"><Icon name={item.icon}/></span><h3>{item.title}</h3><p>{item.text}</p></article>)}</div>
      </section>

      <section className="lp-section" id="trang-thai">
        <div className="lp-section-head"><span className="eyebrow">TRẠNG THÁI THẬT</span><h2>Nói rõ cái gì đang chạy, cái gì chưa.</h2><p>Bản thử nghiệm không giả vờ đã kết nối. Bảng dưới đây khớp với tài liệu kiểm thử của dự án.</p></div>
        <div className="lp-status">{status.map(group => <article key={group.label} className="panel"><div className="lp-status-head"><span className={`tag ${group.tone}`}>{group.label}</span><small>{group.note}</small></div><ul>{group.items.map(item => <li key={item}>{item}</li>)}</ul></article>)}</div>
        <ul className="lp-principles">{principles.map(item => <li key={item}><Icon name="check" size={16}/>{item}</li>)}</ul>
      </section>

      <section className="lp-final panel">
        <h2>Thử ngay với dữ liệu giả lập.</h2>
        <p>Không cần tài khoản. Mỗi phiên dùng thử là một không gian riêng, đặt lại được bất cứ lúc nào.</p>
        <div className="lp-actions lp-actions-center">{cta('Mở không gian dùng thử')}<Link className="button secondary lp-cta" href="/nhan-su">Xem bảng theo dõi cho HR</Link></div>
      </section>
    </main>
    <footer className="lp-footer"><span>FOLLOWTHROUGH · Bản thử nghiệm.</span><span>Không liên kết chính thức với MoMo. Không thực hiện giao dịch.</span></footer>
  </div>;
}

'use client';
import Link from 'next/link';
import { useHub } from './workspace';
import { Icon } from './icons';
import { isDemoSession } from '@/lib/api';

// Suggestion texts are inserted into the editor and processed by the live model, never as fixtures.
// With nobody else in the workspace the speaker assigns the work to themself, so the owner is a real member.
export function suggestion(index: 1 | 2, a: string, b: string | null, taskTitle?: string, projectName?: string) {
  const defaultTitle =
    projectName === 'Sprint & Xử lý sự cố'
      ? 'Xử lý lỗi timeout cổng thanh toán VietQR'
      : projectName === 'Đồ án & Nghiên cứu nhóm'
        ? 'Hoàn thiện báo cáo thử nghiệm mô hình AI'
        : projectName === 'Bàn giao ca & Đối tác'
          ? 'Đối soát chứng từ bàn giao ca tối cho đối tác'
          : 'Chuẩn bị slide báo cáo tiến độ';
  const title = taskTitle || defaultTitle;
  if (!b) return index === 1
    ? `${a}: Mình nhận việc ${title.toLowerCase()}, hạn thứ Sáu tuần này.`
    : `${a}: Chốt dời hạn việc "${title}" sang thứ Hai tuần sau.`;
  return index === 1
    ? `${a}: ${b} ${title.toLowerCase()}, hạn thứ Sáu tuần này nhé.
${b}: Ok mình nhận, thứ Sáu gửi nhóm.`
    : `${b}: Việc "${title}" mình xin dời hạn sang thứ Hai tuần sau nhé.
${a}: Ok, dời hạn sang thứ Hai.`;
}

export function suggestionNames(hub: ReturnType<typeof useHub>) {
  const me = hub.session?.person.display_name || 'Bạn';
  const other = hub.people.find(person => person.id !== hub.session?.person.id)?.display_name || null;
  return [me, other] as const;
}

export function FirstSteps() {
  const hub = useHub();
  if (!hub.session || isDemoSession(hub.session)) return null;
  const steps = [
    { title: 'Giao việc bằng một câu hội thoại', text: 'AI đọc câu, tìm người làm, hạn và trích dẫn nguyên văn làm bằng chứng. Bạn duyệt đề xuất để nó thành công việc.', done: hub.tasks.length > 0, href: '/capture?goi-y=1', action: 'Thử câu gợi ý 1' },
    { title: 'Đổi hạn ở tin nhắn sau', text: 'Câu tiếp theo dời hạn. Hệ thống sửa đúng công việc cũ, giữ lịch sử trước/sau, không tạo bản sao.', done: hub.tasks.some(task => task.version >= 2), href: '/capture?goi-y=2', action: 'Thử câu gợi ý 2' },
    { title: 'Ghi âm hoặc tải biên bản họp', text: 'Giọng nói được chuyển thành chữ để bạn kiểm tra trước khi tạo việc.', done: hub.sources.some(source => source.provider === 'meeting'), href: '/capture?goi-y=3', action: 'Mở ghi âm' },
  ];
  const pending = hub.proposals.filter(proposal => proposal.status === 'pending').length;
  return <section className="panel" aria-label="Bắt đầu trong 3 bước" style={{ padding: 20, marginBottom: 24 }}>
    <div className="section-title"><h2>Bắt đầu trong 3 bước</h2><span className="tag lilac">AI TRỰC TIẾP · DỮ LIỆU CỦA NHÓM</span></div>
    <p className="small-text muted">Mọi kết quả bên dưới do mô hình xử lý trên nội dung bạn gửi. Mời người khác bằng nút “Mã mời” để giao việc cho đúng người.</p>
    {pending > 0 && <div className="info-note" role="status" style={{ marginTop: 12 }}>AI đang chờ bạn xác nhận. <Link className="link-button" href="/inbox">Duyệt {pending} đề xuất ở Inbox AI<Icon name="arrow" size={14}/></Link></div>}
    <ol style={{ listStyle: 'none', padding: 0, margin: '14px 0 0', display: 'grid', gap: 12, gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))' }}>
      {steps.map((step, index) => <li key={step.href} data-done={step.done ? 'true' : 'false'} style={{ border: '1px solid var(--line)', borderRadius: 8, padding: 14, minWidth: 0 }}>
        <strong style={{ display: 'flex', gap: 8, alignItems: 'center' }}>{step.done ? <Icon name="check" size={16}/> : <span className="section-number">{index + 1}</span>}{step.title}</strong>
        <p className="small-text" style={{ marginTop: 6 }}>{step.text}</p>
        <Link className="link-button" href={step.href} style={{ marginTop: 8 }}>{step.action}<Icon name="arrow" size={14}/></Link>
      </li>)}
    </ol>
  </section>;
}

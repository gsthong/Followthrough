import Link from 'next/link';
export default function NotFound() { return <div className="container empty-state"><span className="empty-icon">?</span><h1>Không tìm thấy trang này.</h1><p>Đường dẫn có thể đã thay đổi. Bạn có thể quay lại trang chủ hoặc bắt đầu kiểm tra hội thoại mới.</p><Link className="button primary" href="/">Về trang chủ →</Link></div>; }

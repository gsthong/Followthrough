import type { Metadata } from 'next';
import { AppState } from '@/components/app-state';
import { Shell } from '@/components/shell';
import './globals.css';
export const metadata: Metadata = { title: 'BEFORE — Dừng một nhịp, rõ một bước', description: 'Nhận ra dấu hiệu lừa đảo trước khi chuyển tiền. Đọc cả quá trình hội thoại, xem bằng chứng và biết điều cần xác minh.' };
export default function RootLayout({ children }: { children: React.ReactNode }) { return <html lang="vi"><body><AppState><Shell>{children}</Shell></AppState></body></html>; }

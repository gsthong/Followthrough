import type { Metadata } from 'next';
import { WorkspaceProvider } from '@/components/workspace';
import { Shell } from '@/components/shell';
import './globals.css';
export const metadata: Metadata = { title: 'FOLLOWTHROUGH — Từ hội thoại đến thực thi', description: 'Không gian làm việc thống nhất: ghi nhận cam kết, đối chiếu nguồn, duyệt thay đổi và theo dõi đến cùng.' };
export default function Layout({ children }: { children: React.ReactNode }) { return <html lang="vi"><body><WorkspaceProvider><Shell>{children}</Shell></WorkspaceProvider></body></html>; }

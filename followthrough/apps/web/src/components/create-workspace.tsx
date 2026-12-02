'use client';
import { useState } from 'react';
import type { WorkspaceTemplate } from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';

const templates: { id: WorkspaceTemplate; title: string; subtitle: string }[] = [
  { id: 'sprint_tech', title: 'Đội Sản phẩm / Kỹ thuật', subtitle: 'Sprint & Xử lý sự cố' },
  { id: 'student_project', title: 'Nhóm Sinh viên / Đồ án', subtitle: 'Đồ án & Nghiên cứu nhóm' },
  { id: 'ops_handover', title: 'Vận hành / Đối tác', subtitle: 'Bàn giao ca & Đối tác' },
];

export function CreateWorkspace() {
  const hub = useHub();
  const [workspaceName, setWorkspaceName] = useState(''); const [displayName, setDisplayName] = useState('');
  const [template, setTemplate] = useState<WorkspaceTemplate>('general');
  const [personal, setPersonal] = useState('');
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [rejoinError, setRejoinError] = useState('');
  const create = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy(true); setError('');
    const message = await hub.createWorkspace(workspaceName, displayName, template);
    setBusy(false); if (message) setError(message);
  };
  const rejoin = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy(true); setRejoinError('');
    const message = await hub.rejoin(personal);
    setBusy(false); if (message) setRejoinError(message); else setPersonal('');
  };
  return <div className="create-workspace">
    <form onSubmit={create} className="session-import-form" aria-label="Tạo workspace cho nhóm">
      <h2>Bắt đầu với nhóm của bạn</h2>
      <p>Không cần tài khoản. Tạo workspace trống, nhận mã mời để gửi người cùng nhóm, rồi giao việc bằng hội thoại thật.</p>
      <div className="template-picker" role="group" aria-label="Chọn mẫu dự án ban đầu">
        <span className="template-caption">Mẫu dự án gợi ý (tùy chọn):</span>
        <div className="template-grid">
          {templates.map(item => (
            <button
              key={item.id}
              type="button"
              disabled={busy}
              aria-pressed={template === item.id}
              className={`template-card ${template === item.id ? 'active' : ''}`}
              onClick={() => setTemplate(prev => (prev === item.id ? 'general' : item.id))}
            >
              <strong>{item.title}</strong>
              <small>{item.subtitle}</small>
            </button>
          ))}
        </div>
      </div>
      <label>Tên workspace<input value={workspaceName} maxLength={120} disabled={busy} onChange={event => setWorkspaceName(event.target.value)} required/></label>
      <label>Tên của bạn<input value={displayName} maxLength={120} disabled={busy} onChange={event => setDisplayName(event.target.value)} required/></label>
      {error && <div className="error-box" role="alert">{error}</div>}
      <button className="button primary" disabled={busy || !workspaceName.trim() || !displayName.trim()}>Tạo workspace cho nhóm <Icon name="arrow" size={18}/></button>
    </form>
    <form onSubmit={rejoin} className="session-import-form" aria-label="Vào lại workspace">
      <label>Vào lại bằng mã cá nhân<input value={personal} maxLength={20} autoComplete="off" spellCheck={false} disabled={busy} onChange={event => setPersonal(event.target.value)} placeholder="XXXX-XXXX"/></label>
      {rejoinError && <div className="error-box" role="alert">{rejoinError}</div>}
      <button className="button secondary" disabled={busy || !personal.trim()}>Vào lại</button>
    </form>
  </div>;
}

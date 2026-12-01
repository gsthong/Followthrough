'use client';
import { useState } from 'react';
import { useHub } from './workspace';
import { Icon } from './icons';

export function CreateWorkspace() {
  const hub = useHub();
  const [workspaceName, setWorkspaceName] = useState(''); const [displayName, setDisplayName] = useState('');
  const [personal, setPersonal] = useState('');
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [rejoinError, setRejoinError] = useState('');
  const create = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy(true); setError('');
    const message = await hub.createWorkspace(workspaceName, displayName);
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

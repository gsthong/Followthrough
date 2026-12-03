'use client';
import { useEffect, useRef, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { useHub } from '@/components/workspace';
import { PersonalCodeDialog } from '@/components/invite-panel';

export default function Join() {
  const hub = useHub(); const router = useRouter(); const params = useParams<{ code: string }>();
  const code = useRef(decodeURIComponent(String(params.code || '')));
  const [tab, setTab] = useState<'join' | 'rejoin'>('join');
  const [name, setName] = useState(''); const [personal, setPersonal] = useState('');
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [done, setDone] = useState(false);
  // Remove the invite code from the address bar and history once it has been read.
  useEffect(() => { history.replaceState(null, '', '/join'); }, []);
  useEffect(() => { if (done && !hub.personalCode) router.push('/'); }, [done, hub.personalCode, router]);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy(true); setError('');
    const message = tab === 'join' ? await hub.join(code.current, name) : await hub.rejoin(personal);
    setBusy(false);
    if (message) { setError(message); return; }
    setDone(true);
  };
  return <section className="welcome"><div className="welcome-copy">
    <span className="tag neutral">Không cần tài khoản</span>
    <h1>Tham gia workspace</h1>
    <div className="capture-tabs" role="tablist" aria-label="Cách vào workspace">
      <button role="tab" type="button" aria-selected={tab === 'join'} onClick={() => { setTab('join'); setError(''); }}>Tôi mới vào</button>
      <button role="tab" type="button" aria-selected={tab === 'rejoin'} onClick={() => { setTab('rejoin'); setError(''); }}>Tôi đã có mã cá nhân</button>
    </div>
    <form onSubmit={submit} className="session-import-form">
      {tab === 'join'
        ? <><p>Mã mời: <strong>{code.current.toUpperCase()}</strong>. Nhập tên để mọi người trong nhóm nhận ra bạn.</p><label>Tên của bạn<input value={name} maxLength={120} disabled={busy} onChange={event => setName(event.target.value)} required/></label></>
        : <><p>Nhập mã cá nhân bạn đã lưu khi vào workspace lần đầu.</p><label>Mã cá nhân<input value={personal} maxLength={20} autoComplete="off" spellCheck={false} disabled={busy} onChange={event => setPersonal(event.target.value)} required/></label></>}
      {error && <div className="error-box" role="alert">{error}</div>}
      <button className="button primary" disabled={busy || !(tab === 'join' ? name.trim() : personal.trim())}>{busy ? 'Đang vào…' : tab === 'join' ? 'Vào workspace' : 'Vào lại'}</button>
    </form>
  </div><PersonalCodeDialog/></section>;
}

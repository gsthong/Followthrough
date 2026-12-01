'use client';
import { useEffect, useState } from 'react';
import { api, json, type Invite } from '@/lib/api';
import { useHub } from './workspace';

async function copy(text: string) {
  try { if (!navigator.clipboard?.writeText) return false; await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

export function InvitePanel({ onClose }: { onClose: () => void }) {
  const hub = useHub();
  const [invite, setInvite] = useState<Invite | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<Invite>('/v1/workspaces/current/invite').then(setInvite).catch(err => setError((err as Error).message)); }, []);
  const link = invite?.code ? `${location.origin}/join/${invite.code}` : '';
  const rotate = async () => { setBusy(true); setError(''); try { setInvite(await api<Invite>('/v1/workspaces/current/invite/rotate', json({}))); hub.notify('Đã tạo mã mời mới. Mã cũ không dùng được nữa.'); } catch (err) { setError((err as Error).message); } finally { setBusy(false); } };
  const newPersonal = async () => { setBusy(true); setError(''); try { const result = await api<{ personal_code: string }>('/v1/session/personal-code', json({})); hub.notify(''); onClose(); setTimeout(() => showPersonal(result.personal_code), 0); } catch (err) { setError((err as Error).message); } finally { setBusy(false); } };
  const showPersonal = (code: string) => window.dispatchEvent(new CustomEvent('ft-personal-code', { detail: code }));
  return <div className="modal-backdrop"><div role="dialog" aria-modal="true" aria-labelledby="invite-title" className="confirm-dialog">
    <h2 id="invite-title">Mời người khác vào workspace</h2>
    <p>Gửi mã hoặc link này cho người cùng nhóm. Họ chỉ cần nhập tên, không cần tài khoản.</p>
    {invite?.code ? <><p><strong data-testid="invite-code" style={{ fontSize: 22, letterSpacing: 2 }}>{invite.code}</strong></p><p className="small-text muted" style={{ overflowWrap: 'anywhere' }}>{link}</p><p className="small-text muted">Hết hạn: {invite.expires_at ? new Date(invite.expires_at).toLocaleString('vi-VN') : '—'}</p></> : !error && <p className="small-text muted">{invite ? 'Chưa có mã mời còn hiệu lực.' : 'Đang lấy mã mời…'}</p>}
    {error && <div className="error-box" role="alert">{error}</div>}
    <div className="dialog-actions">
      {invite?.code && <button className="button primary" type="button" onClick={async () => hub.notify(await copy(link) ? 'Đã sao chép link mời.' : 'Không sao chép được. Hãy chép mã ở trên.')}>Sao chép link mời</button>}
      {invite?.can_rotate && <button className="button secondary" type="button" disabled={busy} onClick={() => { void rotate(); }}>Tạo mã mời mới</button>}
    </div>
    <h3 style={{ marginTop: 18 }}>Mã cá nhân của bạn</h3>
    <p className="small-text muted">Mã cá nhân giúp bạn vào lại đúng tài khoản trên máy khác. Nếu làm mất mã, tạo mã mới; mã cũ sẽ hết hiệu lực.</p>
    <div className="dialog-actions">
      <button className="button secondary" type="button" disabled={busy} onClick={() => { void newPersonal(); }}>Tạo mã cá nhân mới</button>
      <button className="button secondary" type="button" onClick={onClose}>Đóng</button>
    </div>
  </div></div>;
}

export function PersonalCodeDialog() {
  const hub = useHub();
  const [extra, setExtra] = useState('');
  useEffect(() => { const listener = (event: Event) => setExtra(String((event as CustomEvent).detail || '')); window.addEventListener('ft-personal-code', listener); return () => window.removeEventListener('ft-personal-code', listener); }, []);
  const code = hub.personalCode || extra;
  if (!code) return null;
  const close = () => { hub.clearPersonalCode(); setExtra(''); };
  return <div className="modal-backdrop"><div role="dialog" aria-modal="true" aria-labelledby="personal-title" className="confirm-dialog">
    <h2 id="personal-title">Lưu mã cá nhân này để vào lại trên máy khác</h2>
    <p><strong data-testid="personal-code" style={{ fontSize: 22, letterSpacing: 2 }}>{code}</strong></p>
    <p className="small-text muted">Trên máy này bạn vẫn được giữ đăng nhập 7 ngày. Mã chỉ hiện một lần; đừng gửi mã cá nhân cho người khác (họ dùng mã mời).</p>
    <div className="dialog-actions">
      <button className="button secondary" type="button" onClick={async () => hub.notify(await copy(code) ? 'Đã sao chép mã cá nhân.' : 'Không sao chép được. Hãy chép mã ở trên.')}>Sao chép mã</button>
      <button className="button primary" type="button" onClick={close}>Tôi đã lưu mã</button>
    </div>
  </div></div>;
}

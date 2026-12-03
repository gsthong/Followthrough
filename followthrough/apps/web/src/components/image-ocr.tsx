'use client';
import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { useHub } from './workspace';
import { Icon } from './icons';

export function ImageOcrCapture({
  disabled,
  onExtracted,
}: {
  disabled: boolean;
  onExtracted: (text: string) => void;
}) {
  const hub = useHub();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setFile(null);
    setPreview('');
    setConsent(false);
    setBusy(false);
    setError('');
    setNotice('');
    if (inputRef.current) inputRef.current.value = '';
  }, [hub.generation, hub.session?.workspace.id]);

  useEffect(() => {
    if (!file) { setPreview(''); return; }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const choose = (selected: File) => {
    setNotice('');
    if (selected.size > 5 * 1024 * 1024) {
      setError('Ảnh chụp tối đa 5 MB.');
      return;
    }
    if (!/\.(png|jpe?g|webp)$/i.test(selected.name)) {
      setError('Chỉ hỗ trợ ảnh PNG, JPG hoặc WebP.');
      return;
    }
    setFile(selected);
    setError('');
  };

  const runOcr = async () => {
    if (!file || !consent || !hub.session || busy || disabled) return;
    setBusy(true);
    setError('');
    setNotice('');
    const form = new FormData();
    form.append('file', file);
    form.append('project_id', hub.session.project.id);
    form.append('consent_to_process', 'true');
    try {
      const result = await api<{ text: string; model_status: string; ingested: boolean }>(
        '/v1/capture/ocr',
        { method: 'POST', body: form },
      );
      if (result.model_status !== 'LIVE_VISION_OCR' || result.ingested !== false || !result.text) {
        throw new Error('Phản hồi OCR chưa hợp lệ. Hãy thử ảnh rõ hơn hoặc dán chữ trực tiếp.');
      }
      onExtracted(result.text);
      setNotice('LIVE_VISION_OCR · Đã chép lời từ ảnh vào ô bên dưới để bạn kiểm tra và sửa trước khi gửi.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="ocr-box" aria-label="Đọc ảnh chụp màn hình chat">
      <div className="ocr-head">
        <Icon name="source" size={17} />
        <div>
          <strong>Ảnh chụp chat Zalo / Messenger (OCR)</strong>
          <p>Trích xuất hội thoại thành văn bản có thể sửa trước khi đưa vào AI — không tự tạo việc.</p>
        </div>
      </div>
      <div className="ocr-controls">
        <label className="button secondary small file-button">
          <Icon name="plus" size={14} />Chọn ảnh chụp chat
          <input
            ref={inputRef}
            aria-label="Tệp ảnh chụp chat"
            type="file"
            accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
            disabled={busy || disabled}
            onChange={e => { if (e.target.files?.[0]) choose(e.target.files[0]); }}
          />
        </label>
        {file && (
          <button
            type="button"
            className="button primary small"
            disabled={busy || disabled || !consent || !hub.ready?.llm_configured}
            onClick={() => { void runOcr(); }}
          >
            {busy ? <><span className="spinner" />Đang đọc ảnh…</> : 'Trích xuất văn bản (OCR)'}
          </button>
        )}
        {file && (
          <button
            type="button"
            className="button ghost small"
            disabled={busy}
            onClick={() => { setFile(null); setConsent(false); if (inputRef.current) inputRef.current.value = ''; }}
          >
            Bỏ ảnh
          </button>
        )}
      </div>
      {file && (
        <label className="ocr-consent">
          <input
            type="checkbox"
            checked={consent}
            disabled={busy || disabled}
            onChange={e => setConsent(e.target.checked)}
          />
          <span>Tôi đồng ý gửi ảnh chụp đã chọn tới mô hình Vision để trích xuất văn bản.</span>
        </label>
      )}
      {preview && (
        <div className="ocr-preview">
          <img src={preview} alt="Xem trước ảnh chụp hội thoại" />
          <small>{file?.name} ({((file?.size || 0) / 1024).toFixed(0)} KB)</small>
        </div>
      )}
      {error && <div className="error-box" role="alert">{error}</div>}
      {notice && <div className="audio-notice" role="status">{notice}</div>}
    </section>
  );
}

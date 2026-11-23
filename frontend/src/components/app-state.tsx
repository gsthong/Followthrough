'use client';
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, type Analysis, type Ready } from '@/lib/api';

type State = {
  text: string; setText: (value: string) => void; consent: boolean; setConsent: (value: boolean) => void;
  files: File[]; setFiles: (value: File[]) => void; source: 'TEXT' | 'SCREENSHOT_OCR' | 'DEMO_CASE'; setSource: (value: State['source']) => void;
  result: Analysis | null; setResult: (value: Analysis | null) => void; ready: Ready | null;
  reset: () => void; generation: number;
};
const Context = createContext<State | null>(null);
export function AppState({ children }: { children: ReactNode }) {
  const [text, setText] = useState(''); const [consent, setConsent] = useState(false);
  const [files, setFiles] = useState<File[]>([]); const [source, setSource] = useState<State['source']>('TEXT');
  const [result, setResult] = useState<Analysis | null>(null); const [ready, setReady] = useState<Ready | null>(null);
  const [generation, setGeneration] = useState(0);
  useEffect(() => { api<Ready>('/ready').then(setReady).catch(() => setReady(null)); }, []);
  const reset = () => { setText(''); setConsent(false); setFiles([]); setSource('TEXT'); setResult(null); setGeneration(value => value + 1); };
  return <Context.Provider value={{ text, setText, consent, setConsent, files, setFiles, source, setSource, result, setResult, ready, reset, generation }}>{children}</Context.Provider>;
}
export function useApp() { const state = useContext(Context); if (!state) throw new Error('AppState missing'); return state; }
export function ModelNotice() {
  const { ready } = useApp();
  return <div className={`model-notice ${ready?.llm_configured ? 'live' : ''}`} role="status">
    <span className="status-dot" /><div><strong>{ready?.llm_configured ? 'Mô hình AI đã được cấu hình' : ready ? 'Chế độ quy tắc giới hạn · RULE_ONLY_FALLBACK' : 'Chưa xác nhận kết nối mô hình'}</strong><p>{ready?.llm_configured ? `Nhà cung cấp: ${ready.provider_label}. Cấu hình không đồng nghĩa đã kiểm tra kết nối; kết quả sẽ báo chế độ thực tế.` : 'Không có kết quả AI trực tiếp được cam kết. Chế độ quy tắc chỉ nhận diện một số dấu hiệu, có thể bỏ sót ngữ cảnh.'}</p></div>
  </div>;
}

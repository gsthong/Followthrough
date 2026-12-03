'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { AudioCapture } from '@/components/audio-capture';
import { ImageOcrCapture } from '@/components/image-ocr';
import { suggestion, suggestionNames } from '@/components/first-steps';
import {
  api,
  avatarTone,
  json,
  isDemoSession,
  dateTime,
  operationLabel,
  sourceLabel,
  statusLabel,
  type Job,
  type SourceItem,
} from '@/lib/api';

function renderHighlightedText(source: SourceItem) {
  const ev = source.evidence[0];
  if (!ev) return <span>{source.text}</span>;
  const points = Array.from(source.text);
  let start = ev.char_start,
    end = ev.char_end;
  if (
    start < 0 ||
    end <= start ||
    end > points.length ||
    points.slice(start, end).join('') !== ev.quote
  ) {
    const index = source.text.indexOf(ev.quote);
    if (!ev.quote || index < 0 || source.text.indexOf(ev.quote, index + ev.quote.length) >= 0)
      return <span>{source.text}</span>;
    start = Array.from(source.text.slice(0, index)).length;
    end = start + Array.from(ev.quote).length;
  }
  return (
    <>
      <span>{points.slice(0, start).join('')}</span>
      <mark className="quote-highlight" title={`Trích dẫn nguyên văn [${start}..${end}]`}>
        {points.slice(start, end).join('')}
      </mark>
      <span>{points.slice(end).join('')}</span>
    </>
  );
}

function normalizeChatLog(raw: string) {
  return raw
    .replace(
      /^\s*\[?\d{1,2}:\d{2}(?::\d{2})?(?:\s+\d{1,2}\/\d{1,2}(?:\/\d{2,4})?)?\]?\s*[-–]?\s*/gm,
      '',
    )
    .replace(
      /^([A-Za-zÀ-ỹ0-9_.\- ]{2,30})\s+\d{1,2}:\d{2}\s*(?:AM|PM|SA|CH)?\s*\n+([^\n]+)/gm,
      '$1: $2',
    )
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

export default function Capture() {
  const hub = useHub();
  const [mode, setMode] = useState<'manual' | 'meeting'>('manual');
  const [text, setText] = useState('');
  const [consent, setConsent] = useState(false);
  const [actor, setActor] = useState('');
  const [eventTime, setEventTime] = useState(new Date().toISOString());
  const [scenarioId, setScenarioId] = useState('');
  const [stepIndex, setStepIndex] = useState(0);
  const [fixture, setFixture] = useState(false);
  const [busy, setBusy] = useState(false);
  const [autoRunning, setAutoRunning] = useState(false);
  const [addingPerson, setAddingPerson] = useState(false);
  const [newPersonName, setNewPersonName] = useState('');
  const [error, setError] = useState('');
  const [job, setJob] = useState<Job | null>(null);
  const [fileName, setFileName] = useState('');
  const [finished, setFinished] = useState<number[]>([]);
  const sequence = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollCount = useRef(0);

  const scenario = hub.scenarios.find(item => item.id === scenarioId);
  const step = scenario?.steps[stepIndex];
  const projectSources = hub.sources.filter(
    item => !hub.session || item.project_id === hub.session.project.id,
  );

  useEffect(() => {
    sequence.current++;
    if (timer.current) clearTimeout(timer.current);
    setText('');
    setConsent(false);
    setActor('');
    setScenarioId('');
    setFixture(false);
    setJob(null);
    setBusy(false);
    setAutoRunning(false);
    setError('');
    setFinished([]);
    return () => {
      sequence.current++;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [hub.generation]);

  const [suggested, setSuggested] = useState(false);
  useEffect(() => {
    if (!hub.session) return;
    const pick = new URLSearchParams(location.search).get('goi-y');
    if (!pick) return;
    history.replaceState(null, '', '/capture');
    const [a, b] = suggestionNames(hub);
    if (pick === '1' || pick === '2') {
      setMode('manual');
      setFixture(false);
      setText(suggestion(pick === '1' ? 1 : 2, a, b, hub.tasks[0]?.title, hub.session.project.name));
      setSuggested(true);
    } else if (pick === '3') {
      setMode('meeting');
      setFixture(false);
    }
  }, [hub.session?.workspace.id, hub.people.length, hub.tasks.length]);

  const detectSpeaker = (raw: string) => {
    if (!hub.session?.synthetic) return;
    const match = raw.match(/^\s*([A-Za-zÀ-ỹ0-9_.\- ]{2,25})\s*:/);
    if (!match) return;
    const prefix = match[1].trim().toLowerCase();
    const matched = hub.people.find(
      person =>
        person.display_name.toLowerCase() === prefix ||
        person.aliases?.some(alias => alias.toLowerCase() === prefix),
    );
    if (matched && !actor) setActor(matched.id);
  };

  const chooseStep = (id: string, index: number) => {
    const selected = hub.scenarios.find(item => item.id === id);
    const selectedStep = selected?.steps[index];
    if (!selectedStep) return;
    sequence.current++;
    if (timer.current) clearTimeout(timer.current);
    setScenarioId(id);
    setStepIndex(index);
    setText(selectedStep.text);
    setMode(selectedStep.source_type);
    setEventTime(selectedStep.occurred_at);
    const person = hub.people.find(
      p =>
        p.display_name === selectedStep.actor_alias ||
        p.aliases?.includes(selectedStep.actor_alias),
    );
    setActor(person?.id || '');
    setFixture(true);
    setError('');
    setJob(null);
    setConsent(false);
    setBusy(false);
    setAutoRunning(false);
    setFileName('');
  };

  const poll = async (id: string, current: number) => {
    if (current !== sequence.current) return;
    try {
      const value = await api<Job>(`/v1/jobs/${id}`);
      if (current !== sequence.current) return;
      setJob(value);
      if (['succeeded', 'failed'].includes(value.state)) {
        setBusy(false);
        await hub.refresh();
        if (value.state === 'succeeded' && fixture)
          setFinished(previous => Array.from(new Set([...previous, stepIndex])));
        return;
      }
      if (++pollCount.current >= 60) {
        setBusy(false);
        setError(
          'Chưa có kết quả sau một phút. Công việc xử lý vẫn có mã để bạn kiểm tra lại, không được coi là thành công.',
        );
        return;
      }
      timer.current = setTimeout(
        () => void poll(id, current),
        pollCount.current === 1 ? 350 : 850,
      );
    } catch (err) {
      if (current === sequence.current) {
        setError((err as Error).message);
        setBusy(false);
      }
    }
  };

  const ingest = async () => {
    if (!hub.session || !consent || !text.trim()) return;
    const current = ++sequence.current;
    setBusy(true);
    setError('');
    setJob(null);
    pollCount.current = 0;
    try {
      const result = await api<{ job_id: string; source_event_id: string; model_status: string }>(
        `/v1/ingest/${mode === 'meeting' ? 'transcript' : 'text'}`,
        json({
          project_id: hub.session.project.id,
          text,
          occurred_at: eventTime,
          timezone: hub.session.workspace.timezone,
          actor_id: actor || null,
          source_type: mode,
          consent_to_process: true,
          fixture_mode: fixture,
          external_event_id: `web-${crypto.randomUUID()}`,
        }),
      );
      if (current !== sequence.current) return;
      setJob({ id: result.job_id, state: 'pending', attempts: 0, error: null, result: null });
      void poll(result.job_id, current);
    } catch (err) {
      if (current === sequence.current) {
        setError((err as Error).message);
        setBusy(false);
      }
    }
  };

  const runAllSteps = async () => {
    if (!hub.session || !scenario || busy || !consent) return;
    const current = ++sequence.current;
    setBusy(true);
    setAutoRunning(true);
    setError('');
    try {
      for (let idx = 0; idx < scenario.steps.length; idx++) {
        if (current !== sequence.current) return;
        const s = scenario.steps[idx];
        const person = hub.people.find(
          p => p.display_name === s.actor_alias || p.aliases?.includes(s.actor_alias),
        );
        setStepIndex(idx);
        setText(s.text);
        setMode(s.source_type);
        setEventTime(s.occurred_at);
        setActor(person?.id || '');
        setFixture(true);
        const res = await api<{ job_id: string }>(
          `/v1/ingest/${s.source_type === 'meeting' ? 'transcript' : 'text'}`,
          json({
            project_id: hub.session.project.id,
            text: s.text,
            occurred_at: s.occurred_at,
            timezone: hub.session.workspace.timezone,
            actor_id: person?.id || null,
            source_type: s.source_type,
            consent_to_process: true,
            fixture_mode: true,
            external_event_id: `web-${crypto.randomUUID()}`,
          }),
        );
        let succeeded = false;
        for (let attempt = 0; attempt < 90; attempt++) {
          const j = await api<Job>(`/v1/jobs/${res.job_id}`);
          if (current !== sequence.current) return;
          setJob(j);
          if (j.state === 'succeeded') {
            succeeded = true;
            setFinished(prev => Array.from(new Set([...prev, idx])));
            break;
          }
          if (j.state === 'failed') throw new Error(j.error || 'Bước kịch bản thất bại');
          await new Promise(r => setTimeout(r, 1000));
        }
        if (!succeeded)
          throw new Error(
            `Bước ${idx + 1} chưa có kết quả sau 90 lần kiểm tra. Đã dừng kịch bản; không coi bước này thành công hay gửi bước kế tiếp.`,
          );
      }
      await hub.refresh();
    } catch (err) {
      if (current === sequence.current) setError((err as Error).message);
    } finally {
      if (current === sequence.current) {
        setBusy(false);
        setAutoRunning(false);
      }
    }
  };

  const file = async (selected: File) => {
    if (selected.size > 100 * 1024) {
      setError('Tệp văn bản cần nhỏ hơn hoặc bằng 100 KB.');
      return;
    }
    if (!/\.(txt|md|vtt|srt)$/i.test(selected.name)) {
      setError('Chỉ hỗ trợ TXT, MD, VTT hoặc SRT. Chưa có phiên âm âm thanh khả dụng.');
      return;
    }
    const value = await selected.text();
    if (value.length > 80000) {
      setError('Văn bản tối đa 80.000 ký tự. Hãy chia nội dung trước khi gửi.');
      return;
    }
    setText(value);
    setFixture(false);
    setFileName(selected.name);
    setError('');
    detectSpeaker(value);
  };

  const receiveTranscript = (value: string) => {
    setText(value);
    setFixture(false);
    setJob(null);
    setConsent(false);
    setFileName('Văn bản từ ASR — hãy kiểm tra và sửa');
    setError('');
    detectSpeaker(value);
  };

  const retry = async () => {
    if (!job) return;
    const current = ++sequence.current;
    setBusy(true);
    setError('');
    pollCount.current = 0;
    try {
      await api(`/v1/jobs/${job.id}/retry`, { method: 'POST' });
      void poll(job.id, current);
    } catch (err) {
      setBusy(false);
      setError((err as Error).message);
    }
  };

  const quickAddPerson = async () => {
    if (!newPersonName.trim() || busy) return;
    try {
      const created = await api<{ id: string; display_name: string }>(
        '/v1/people',
        json({ display_name: newPersonName.trim() }),
      );
      await hub.refresh();
      setActor(created.id);
      setNewPersonName('');
      setAddingPerson(false);
      hub.notify(`Đã thêm ${created.display_name} vào danh sách thành viên.`);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="page capture-page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Ghi nhận trước khi cam kết bị trôi</div>
          <h1>Từ lời nói, thành việc rõ ràng.</h1>
          <p>Nhìn lại người phụ trách, thời hạn và thay đổi trước khi xác nhận.</p>
        </div>
        <Link className="button secondary" href="/tasks">
          Tạo thủ công thay thế <Icon name="arrow" size={16} />
        </Link>
      </div>

      <div className="capture-grid">
        <section className="capture-panel panel">
          <div className="panel-heading">
            <span className="section-number">01</span>
            <div>
              <h2>Nội dung cần ghi nhận</h2>
              <p>Nguồn dữ liệu do bạn chủ động chọn và xác nhận trước khi xử lý.</p>
            </div>
          </div>

          <div className="capture-tabs" role="tablist" aria-label="Loại nội dung">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'manual'}
              disabled={busy}
              onClick={() => {
                setMode('manual');
                setFixture(false);
              }}
            >
              <Icon name="source" size={16} />
              Hội thoại / ghi chú
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'meeting'}
              disabled={busy}
              onClick={() => {
                setMode('meeting');
                setFixture(false);
              }}
            >
              <Icon name="meetings" size={16} />
              Biên bản cuộc họp
            </button>
          </div>

          <div className="capture-editor">
            {mode === 'meeting' && (
              <div className="transcript-import">
                <label className="button secondary small file-button">
                  <Icon name="plus" size={15} />
                  Chọn tệp biên bản
                  <input
                    type="file"
                    disabled={busy}
                    accept=".txt,.md,.vtt,.srt"
                    onChange={event => {
                      if (event.target.files?.[0]) void file(event.target.files[0]);
                    }}
                  />
                </label>
                <span>{fileName || 'TXT, MD, VTT, SRT · Tối đa 100 KB'}</span>
                <p>
                  Đọc lại và sửa nội dung trước khi gửi. Không tự nhận diện người nói hay giả tạo
                  dấu thời gian.
                </p>
              </div>
            )}

            {mode === 'meeting' && !fixture && (
              <AudioCapture disabled={busy} onTranscript={receiveTranscript} />
            )}

            {mode === 'manual' && !fixture && (
              <ImageOcrCapture
                disabled={busy}
                onExtracted={extracted => {
                  setText(extracted);
                  setFixture(false);
                  setJob(null);
                  setSuggested(false);
                  detectSpeaker(extracted);
                }}
              />
            )}

            <div className="editor-label">
              <label htmlFor="capture-text">
                {mode === 'meeting' ? 'Nội dung biên bản' : 'Hội thoại hoặc ghi chú của bạn'}
              </label>
              <div className="editor-tools">
                {suggested && <span className="tag neutral">Câu gợi ý</span>}
                {text.trim().length > 0 && !fixture && (
                  <button
                    type="button"
                    className="link-button"
                    disabled={busy}
                    onClick={() => {
                      const cleaned = normalizeChatLog(text);
                      setText(cleaned);
                      detectSpeaker(cleaned);
                      hub.notify('Đã làm sạch dấu thời gian Zalo / Google Meet.');
                    }}
                  >
                    Làm sạch định dạng chat (Zalo/Meet)
                  </button>
                )}
                <span>{text.length.toLocaleString('vi-VN')} / 80.000</span>
              </div>
            </div>

            <textarea
              id="capture-text"
              rows={9}
              value={text}
              disabled={busy}
              maxLength={80000}
              onChange={event => {
                const val = event.target.value;
                setText(val);
                setFixture(false);
                setJob(null);
                setSuggested(false);
                detectSpeaker(val);
              }}
              placeholder={
                'Bảo: An hoàn thiện tài liệu API trước 28/11 nhé.\nAn: Mình nhận việc này.\n\nGiữ nguyên lời thoại và ngữ cảnh. Đừng thêm người hay hạn nếu chưa rõ.'
              }
            />

            <div className="speaker-pills" aria-label="Chọn nhanh người phát biểu">
              <span>Người nói nhanh:</span>
              <button
                type="button"
                className={!actor ? 'active' : ''}
                disabled={busy}
                onClick={() => {
                  setActor('');
                  setFixture(false);
                }}
              >
                Tự động / Chưa gán
              </button>
              {hub.people.map(person => (
                <button
                  type="button"
                  key={person.id}
                  className={actor === person.id ? 'active' : ''}
                  disabled={busy}
                  onClick={() => {
                    setActor(person.id);
                    setFixture(false);
                  }}
                >
                  {person.display_name}
                </button>
              ))}
              <button
                type="button"
                className="pill-add"
                disabled={busy}
                onClick={() => setAddingPerson(!addingPerson)}
              >
                + Thêm người
              </button>
            </div>

            {addingPerson && (
              <div className="quick-person-bar">
                <input
                  value={newPersonName}
                  disabled={busy}
                  onChange={event => setNewPersonName(event.target.value)}
                  maxLength={120}
                  placeholder="Nhập tên thành viên mới (ví dụ: Minh, Chị Lan)…"
                />
                <button
                  type="button"
                  className="button primary small"
                  disabled={busy || !newPersonName.trim()}
                  onClick={() => {
                    void quickAddPerson();
                  }}
                >
                  Lưu
                </button>
                <button
                  type="button"
                  className="button ghost small"
                  onClick={() => {
                    setAddingPerson(false);
                    setNewPersonName('');
                  }}
                >
                  Đóng
                </button>
              </div>
            )}

            <div className="capture-context">
              <label>
                Người gửi / phát biểu
                <select
                  disabled={busy}
                  value={actor}
                  onChange={event => {
                    setActor(event.target.value);
                    setFixture(false);
                  }}
                >
                  <option value="">Chưa xác định</option>
                  {hub.people.map(person => (
                    <option key={person.id} value={person.id}>
                      {person.display_name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Thời điểm nguồn
                <input
                  disabled={busy}
                  type="datetime-local"
                  value={new Date(new Date(eventTime).getTime() + 7 * 3600000)
                    .toISOString()
                    .slice(0, 16)}
                  onChange={event => {
                    if (event.target.value) {
                      setEventTime(new Date(`${event.target.value}+07:00`).toISOString());
                      setFixture(false);
                    }
                  }}
                />
                <small>Asia/Ho_Chi_Minh · dùng để hiểu “mai”, “ngày mốt”, “thứ sáu”</small>
              </label>
            </div>

            {fixture && step && (
              <div className="fixture-indicator">
                <span className="tag indigo">DEMO_FIXTURE</span>
                <p>
                  Nội dung và thời điểm mẫu giữ nguyên. Chạy bộ xử lý kịch bản cố định, không gọi AI
                  hay Slack/Trello thật. Chỉnh nội dung sẽ tắt chế độ mẫu.
                </p>
              </div>
            )}

            {!fixture && !hub.ready?.llm_configured && (
              <div className="unavailable-note">
                <strong>AI trực tiếp chưa khả dụng.</strong>
                <p>
                  Nội dung tùy ý sẽ báo AI_UNAVAILABLE, không được thay bằng kết quả mẫu. Bạn có thể
                  tạo việc thủ công hoặc chọn kịch bản cố định bên cạnh.
                </p>
              </div>
            )}

            <div className="consent-box">
              <label>
                <input
                  type="checkbox"
                  checked={consent}
                  disabled={busy}
                  onChange={event => setConsent(event.target.checked)}
                />
                <span>Tôi có quyền chia sẻ nội dung này và đồng ý xử lý để ghi nhận cam kết.</span>
              </label>
              <p>
                Nội dung được lưu như nguồn trong không gian hiện tại. Nếu AI được cấu hình, văn bản
                có thể được gửi tới nhà cung cấp đó. Không gửi bí mật hoặc ghi âm người khác khi
                chưa được phép. <Link href="/settings">Xem lưu giữ dữ liệu</Link>.
              </p>
            </div>

            {error && (
              <div className="error-box" role="alert">
                {error}
              </div>
            )}

            <button
              type="button"
              className="button primary wide"
              disabled={busy || !text.trim() || !consent}
              onClick={ingest}
            >
              {busy ? (
                <>
                  <span className="spinner" />
                  {autoRunning ? 'Đang chạy kịch bản liên tiếp…' : 'Đang chờ bộ xử lý…'}
                </>
              ) : (
                <>
                  <span>{fixture ? 'Chạy bước mẫu đã chọn' : 'Gửi nội dung để xử lý'}</span>
                  <Icon name="arrow" size={16} />
                </>
              )}
            </button>

            {job && (
              <div className={`job-card ${job.state}`} aria-live="polite">
                <div>
                  <strong>{statusLabel[job.state] || 'Đang kiểm tra'}</strong>
                  <span className="tag neutral">{job.result?.model_status || 'HÀNG ĐỢI'}</span>
                </div>
                <small>
                  Mã xử lý {job.id.slice(0, 8)} · {job.attempts} lần thử
                </small>
                {job.error && <p>{job.error}</p>}
                {job.state === 'succeeded' && (
                  <>
                    <p>
                      {job.result?.task_ids.length || 0} công việc liên quan ·{' '}
                      {job.result?.proposal_ids.length || 0} đề xuất · {job.result?.ignored || 0}{' '}
                      nội dung không tạo thay đổi.
                    </p>
                    <div className="job-links">
                      <Link href="/inbox">
                        Xem đề xuất cần duyệt <Icon name="arrow" size={14} />
                      </Link>
                      <Link href="/tasks">
                        Xem bảng công việc <Icon name="arrow" size={14} />
                      </Link>
                    </div>
                  </>
                )}
                {['failed', 'retry'].includes(job.state) && (
                  <button
                    type="button"
                    className="button secondary small"
                    disabled={busy}
                    onClick={retry}
                  >
                    Thử xử lý lại
                  </button>
                )}
                {!['succeeded', 'failed'].includes(job.state) && !busy && (
                  <button
                    type="button"
                    className="button secondary small"
                    onClick={() => {
                      setBusy(true);
                      pollCount.current = 0;
                      void poll(job.id, sequence.current);
                    }}
                  >
                    Kiểm tra lại trạng thái
                  </button>
                )}
              </div>
            )}
          </div>
        </section>

        <aside className="capture-aside">
          {isDemoSession(hub.session) && (
            <section className="scenario-panel panel">
              <div className="scenario-panel-heading">
                <span className="tag neutral">Dữ liệu giả lập</span>
                <h2>Thử một việc qua nhiều nguồn</h2>
                <p>
                  Chạy từng bước qua API thật. Kết quả do bộ kịch bản cố định tạo ra, không phải mô
                  hình trực tiếp.
                </p>
              </div>
              <label className="scenario-select">
                Chọn kịch bản
                <select
                  disabled={busy}
                  value={scenarioId}
                  onChange={event => {
                    setFinished([]);
                    chooseStep(event.target.value, 0);
                  }}
                >
                  <option value="">Chọn để xem nội dung mẫu</option>
                  {hub.scenarios.map(item => (
                    <option key={item.id} value={item.id}>
                      {item.title}
                    </option>
                  ))}
                </select>
              </label>

              {scenario ? (
                <div className="scenario-steps">
                  {scenario.steps.map((item, index) => (
                    <button
                      type="button"
                      className={`scenario-step ${stepIndex === index ? 'active' : ''} ${
                        finished.includes(index) ? 'finished' : ''
                      }`}
                      disabled={busy}
                      key={index}
                      onClick={() => chooseStep(scenario.id, index)}
                    >
                      <span>
                        {finished.includes(index) ? <Icon name="check" size={12} /> : index + 1}
                      </span>
                      <div>
                        <strong>{operationLabel[item.expected_operation] || 'Đối chiếu nguồn'}</strong>
                        <p>{item.text}</p>
                        <small>
                          {item.actor_alias} · {dateTime(item.occurred_at)}
                        </small>
                      </div>
                    </button>
                  ))}
                  <button
                    type="button"
                    className="button secondary small wide scenario-autorun"
                    disabled={busy || !consent}
                    onClick={() => {
                      void runAllSteps();
                    }}
                  >
                    Chạy liên tiếp cả kịch bản ({scenario.steps.length} bước)
                  </button>
                </div>
              ) : (
                <div className="scenario-placeholder">
                  <Icon name="source" size={24} />
                  <p>Cuộc họp tạo việc. Hội thoại đổi hạn. Lời nhắc gắn nguồn — vẫn cùng một ID.</p>
                </div>
              )}
            </section>
          )}

          <div className="capture-guidance">
            <h3>Nguyên tắc tiếp nhận nguồn</h3>
            <ul>
              <li>Người nói không mặc định là người nhận việc.</li>
              <li>Hạn chưa rõ được giữ là chưa rõ.</li>
              <li>Đề xuất sửa / hủy / hoàn thành cần duyệt.</li>
              <li>Không giả đồng bộ khi chưa có kết nối.</li>
            </ul>
          </div>

          <div className="audio-unavailable">
            <Icon name="meetings" size={18} />
            <div>
              <strong>Âm thanh phụ thuộc ASR được cấu hình</strong>
              <p>
                Chọn chế độ biên bản để xem trạng thái thật. Chưa có ASR thì mic/tải âm thanh bị
                tắt; biên bản văn bản vẫn dùng được.
              </p>
            </div>
          </div>
        </aside>
      </div>

      <section className="conversation-stream panel">
        <div className="panel-heading">
          <span className="section-number">02</span>
          <div>
            <h2>Luồng hội thoại đã lưu ({projectSources.length})</h2>
            <p>
              Mỗi tin nhắn hoặc biên bản được lưu bền vững vào bảng <code>source_events</code>{' '}
              (PostgreSQL), kèm trạng thái xử lý và vùng trích dẫn nguyên văn{' '}
              <code>char_start..char_end</code>.
            </p>
          </div>
        </div>

        {projectSources.length > 0 ? (
          <div className="stream-list">
            {projectSources.map(item => (
              <article className="stream-item" key={item.id}>
                <div className="stream-item-head">
                  <div className="stream-speaker">
                    <span className={`avatar ${avatarTone(item.actor_name)}`}>{(item.actor_name || 'N').slice(0, 1)}</span>
                    <strong>{item.actor_name || 'Chưa gán người nói'}</strong>
                    <span className="tag neutral">
                      {sourceLabel[item.provider] || item.provider}
                    </span>
                    {item.fixture_mode && <span className="tag indigo">DEMO_FIXTURE</span>}
                  </div>
                  <div className="stream-meta">
                    <span>{dateTime(item.occurred_at)}</span>
                    <code>#{item.id.slice(0, 8)}</code>
                    {item.job && (
                      <span
                        className={`status-badge ${
                          item.job.state === 'succeeded'
                            ? 'done'
                            : item.job.state === 'failed'
                              ? 'rejected'
                              : 'pending'
                        }`}
                      >
                        {statusLabel[item.job.state] || item.job.state}
                      </span>
                    )}
                  </div>
                </div>
                <div className="stream-item-body">{renderHighlightedText(item)}</div>
                <div className="stream-item-foot">
                  {item.evidence.length > 0 ? (
                    <span>
                      Trích dẫn nguyên văn: ký tự{' '}
                      <code>
                        {item.evidence[0].char_start}..{item.evidence[0].char_end}
                      </code>{' '}
                      ({item.evidence.length} bằng chứng)
                    </span>
                  ) : (
                    <span>Tin nhắn đã lưu nguồn (không trích xuất cam kết mới)</span>
                  )}
                  {item.job?.result && (
                    <div className="stream-links">
                      {(item.job.result.task_ids?.length || 0) > 0 && (
                        <Link href="/tasks">
                          Công việc ({item.job.result.task_ids.length}){' '}
                          <Icon name="arrow" size={12} />
                        </Link>
                      )}
                      {(item.job.result.proposal_ids?.length || 0) > 0 && (
                        <Link href="/inbox">
                          Đề xuất ({item.job.result.proposal_ids.length}){' '}
                          <Icon name="arrow" size={12} />
                        </Link>
                      )}
                    </div>
                  )}
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="empty-small">
            Chưa có tin nhắn hay biên bản nào được lưu trong dự án này. Hãy gửi một đoạn hội thoại
            hoặc chạy kịch bản mẫu ở trên để xem luồng lưu trữ trực tiếp.
          </div>
        )}
      </section>
    </div>
  );
}

'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useHub } from '@/components/workspace';
import { TaskDetail } from '@/components/task-detail';
import { Icon } from '@/components/icons';
import { api, json } from '@/lib/api';

type Answer = {
  answer: string;
  citations: { task_id: string; evidence_id: string | null }[];
  unknowns: string[];
  model_status: 'LIVE_AI';
};

const prompts = [
  [
    'today',
    'Hôm nay ưu tiên gì?',
    'Hôm nay tôi nên ưu tiên những công việc nào? Hãy dựa trên hạn, người phụ trách và trạng thái đã ghi nhận.',
    'today',
    'tone-cobalt',
  ],
  [
    'blocked',
    'Đang vướng ở đâu?',
    'Những công việc nào đang bị chặn hoặc chờ người khác? Nêu điều đã biết và điều cần làm rõ.',
    'clock',
    'tone-coral',
  ],
  [
    'deadline',
    'Vì sao hạn thay đổi?',
    'Các công việc đã thay đổi hạn gần đây vì sao? Chỉ giải thích khi có lịch sử và bằng chứng.',
    'history',
    'tone-amber',
  ],
  [
    'report',
    'Soạn nháp báo cáo',
    'Soạn bản nháp báo cáo tiến độ ngắn từ công việc hiện tại: đã xong, đang làm, đang chờ và điều cần xác nhận. Không khẳng định đã gửi báo cáo.',
    'source',
    'tone-emerald',
  ],
] as const;

export default function Assistant() {
  const hub = useHub();
  const [question, setQuestion] = useState('');
  const [project, setProject] = useState('');
  const [consent, setConsent] = useState(false);
  const [result, setResult] = useState<Answer | null>(null);
  const [submitted, setSubmitted] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [taskId, setTaskId] = useState<string | null>(null);
  const version = useRef(0);
  const close = useCallback(() => setTaskId(null), []);

  useEffect(() => {
    version.current++;
    setQuestion('');
    setProject('');
    setConsent(false);
    setResult(null);
    setSubmitted('');
    setBusy(false);
    setError('');
    setTaskId(null);
    return () => {
      version.current++;
    };
  }, [hub.generation, hub.session?.workspace.id]);

  const ask = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!question.trim() || !consent || busy) return;
    const current = ++version.current;
    const snapshot = question.trim();
    setBusy(true);
    setError('');
    setResult(null);
    setSubmitted(snapshot);
    try {
      const response = await api<Answer>(
        '/v1/assistant/ask',
        json({
          question: snapshot,
          consent_to_process: true,
          ...(project ? { project_id: project } : {}),
        }),
      );
      if (current !== version.current) return;
      if (
        response.model_status !== 'LIVE_AI' ||
        typeof response.answer !== 'string' ||
        !Array.isArray(response.citations) ||
        !Array.isArray(response.unknowns)
      ) {
        throw new Error(
          'Máy chủ chưa trả về câu trả lời AI hợp lệ. Không hiển thị kết quả giả thay thế.',
        );
      }
      setResult(response);
    } catch (err) {
      if (current === version.current) setError((err as Error).message);
    } finally {
      if (current === version.current) setBusy(false);
    }
  };

  const cancel = () => {
    version.current++;
    setBusy(false);
    setSubmitted('');
    setResult(null);
    setError('');
  };

  return (
    <div className="page assistant-page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Truy vấn có nguồn · Không suy diễn ngoài dữ liệu</div>
          <h1>Trợ lý không gian</h1>
          <p>Nhìn rõ tiến độ và lý do thay đổi — chỉ trả lời trong phạm vi đã được cấp quyền.</p>
        </div>
        <span className={`tag ${hub.ready?.llm_configured ? 'mint' : 'neutral'}`}>
          {hub.ready?.llm_configured
            ? 'AI đã cấu hình · Kết quả thực tế hiển thị sau khi hỏi'
            : 'AI chưa được xác nhận khả dụng'}
        </span>
      </div>

      <div className="assistant-grid">
        <section className="assistant-main">
          <div className="assistant-prompts" aria-label="Câu hỏi gợi ý">
            {prompts.map(([id, title, text, icon, tone]) => (
              <button
                type="button"
                disabled={busy}
                key={id}
                className={`prompt-card ${tone}`}
                onClick={() => {
                  setQuestion(text);
                  setResult(null);
                  setError('');
                }}
              >
                <span className="prompt-badge">
                  <Icon name={icon === 'history' ? 'undo' : icon} size={16} />
                </span>
                <span>{title}</span>
                <Icon name="arrow" size={14} />
              </button>
            ))}
          </div>

          <form className="assistant-form panel" onSubmit={ask}>
            <div className="panel-heading">
              <Icon name="assistant" size={20} />
              <div>
                <h2>Đặt câu hỏi từ dữ liệu không gian</h2>
                <p>Câu trả lời gắn trích dẫn công việc và liệt kê phần chưa đủ dữ liệu.</p>
              </div>
            </div>

            <div className="assistant-form-body">
              <label htmlFor="assistant-question">Câu hỏi của bạn</label>
              <textarea
                id="assistant-question"
                value={question}
                maxLength={2000}
                rows={4}
                disabled={busy}
                onChange={event => setQuestion(event.target.value)}
                placeholder="Ví dụ: Tài liệu API đang chờ gì, và vì sao đổi hạn?"
              />

              <div className="assistant-context">
                <label>
                  Phạm vi dự án
                  <select value={project} disabled={busy} onChange={event => setProject(event.target.value)}>
                    <option value="">Toàn bộ không gian được cấp quyền</option>
                    {hub.projects.map(item => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <span>{question.length.toLocaleString('vi-VN')} / 2.000</span>
              </div>

              <div className="consent-box">
                <label>
                  <input
                    type="checkbox"
                    checked={consent}
                    disabled={busy}
                    onChange={event => setConsent(event.target.checked)}
                  />
                  <span>
                    Tôi đồng ý gửi câu hỏi và ngữ cảnh công việc liên quan tới nhà cung cấp AI để tạo
                    câu trả lời.
                  </span>
                </label>
                <p>
                  Ngữ cảnh có thể gồm tiêu đề, người phụ trách, hạn, trạng thái, lịch sử và trích
                  dẫn trong phạm vi đã chọn. Không gửi bí mật; chính sách lưu giữ của nhà cung cấp
                  phụ thuộc cấu hình vận hành.
                </p>
              </div>

              {error && (
                <div className="error-box" role="alert">
                  <strong>Chưa có câu trả lời.</strong>
                  <p>{error}</p>
                  <span>Nội dung vẫn ở đây để bạn kiểm tra hoặc thử lại. Không thay bằng kết quả mẫu.</span>
                </div>
              )}

              <div className="assistant-submit">
                <button
                  type="submit"
                  className="button primary"
                  disabled={busy || !consent || !question.trim()}
                >
                  {busy ? (
                    <>
                      <span className="spinner" />
                      Đang đối chiếu ngữ cảnh…
                    </>
                  ) : (
                    <>
                      <Icon name="search" size={16} />
                      Hỏi trợ lý
                    </>
                  )}
                </button>
                {busy && (
                  <button className="button secondary" type="button" onClick={cancel}>
                    Bỏ qua phản hồi này
                  </button>
                )}
              </div>
            </div>
          </form>

          {result && (
            <section className="assistant-answer panel" aria-live="polite">
              <div className="assistant-answer-top">
                <span className="tag indigo">LIVE_AI · Kết quả trực tiếp từ mô hình</span>
                <Icon name="source" size={18} />
              </div>
              <p className="assistant-submitted">{submitted}</p>
              <h2>Góc nhìn từ dữ liệu hiện có</h2>
              <div className="assistant-answer-text">{result.answer}</div>

              <div className="assistant-citations">
                <h3>Công việc và nguồn để đối chiếu</h3>
                {result.citations.length ? (
                  result.citations.map((citation, index) => {
                    const task = hub.tasks.find(item => item.id === citation.task_id);
                    return (
                      <button
                        type="button"
                        key={`${citation.task_id}-${citation.evidence_id}-${index}`}
                        onClick={() => setTaskId(citation.task_id)}
                        className="assistant-citation"
                      >
                        <span>{index + 1}</span>
                        <div>
                          <strong>{task?.title || 'Mở công việc được trích dẫn'}</strong>
                          <small>
                            {citation.evidence_id
                              ? 'Có bằng chứng liên quan · Xem trong mục Nguồn'
                              : 'Trạng thái công việc · Không có trích dẫn cụ thể'}
                          </small>
                        </div>
                        <Icon name="arrow" size={15} />
                      </button>
                    );
                  })
                ) : (
                  <p className="small-text muted">
                    Không có trích dẫn công việc được trả về. Đừng coi nội dung này là thông tin đã
                    được kiểm chứng.
                  </p>
                )}
              </div>

              {result.unknowns.length > 0 && (
                <div className="uncertainty-note">
                  <strong>Điều chưa đủ dữ liệu</strong>
                  <ul>
                    {result.unknowns.map((unknown, index) => (
                      <li key={index}>{unknown}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="assistant-draft-note">
                <Icon name="source" size={16} />
                <p>
                  Câu trả lời là gợi ý hoặc bản nháp để bạn kiểm tra. Không có công việc nào được
                  tạo, hoàn thành, đổi hạn hay báo cáo được gửi chỉ vì câu trả lời này.
                </p>
              </div>
            </section>
          )}
        </section>

        <aside className="assistant-aside">
          <section className="panel assistant-principles">
            <h2>Nguyên tắc trả lời có căn cứ</h2>
            <ul>
              <li>
                <span className="principle-dot d0" aria-hidden="true" />
                <span>
                  Câu trả lời chỉ dựa trên ngữ cảnh được máy chủ cung cấp trong không gian hiện tại.
                </span>
              </li>
              <li>
                <span className="principle-dot d1" aria-hidden="true" />
                <span>
                  Chọn nguồn trích dẫn để mở công việc chính và tự kiểm tra lịch sử từng phiên bản.
                </span>
              </li>
              <li>
                <span className="principle-dot d2" aria-hidden="true" />
                <span>
                  Chưa có dữ liệu thì tách riêng mục “Điều chưa đủ dữ liệu”; không tự đoán người hay
                  hạn.
                </span>
              </li>
              <li>
                <span className="principle-dot d3" aria-hidden="true" />
                <span>
                  Nếu mô hình không khả dụng, hiển thị lỗi thật — không thay bằng kịch bản mẫu.
                </span>
              </li>
            </ul>
          </section>

          <div className="context-note">
            <Icon name="clock" size={17} />
            <p>
              Thông tin có thể thay đổi sau khi trả lời. Hãy mở công việc để xem phiên bản mới nhất
              trước khi quyết định.
            </p>
          </div>
        </aside>
      </div>

      {taskId && <TaskDetail id={taskId} close={close} />}
    </div>
  );
}

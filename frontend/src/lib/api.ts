export type Message = { message_id: string; speaker: 'USER' | 'OTHER' | 'UNKNOWN'; text: string };
export type Evidence = { evidence_id: string; message_id: string; quote: string; char_start: number; char_end: number; signal_type: string; interpretation: string; strength: string };
export type Verdict = 'LOW_OBSERVED_RISK' | 'CAUTION' | 'HIGH_CONCERN' | 'INSUFFICIENT_EVIDENCE';
export type Analysis = {
  case_id: string; verdict: Verdict; risk_score: number; summary_vi: string;
  model_status: 'LIVE_AI' | 'RULE_ONLY_FALLBACK'; model_notice: string; messages: Message[]; evidence: Evidence[];
  stages: { stage: string; first_observed_message_id: string; supporting_evidence_ids: string[]; reasoning: string }[];
  sensitive_actions: { action_type: string; status: string; evidence_ids: string[]; amount: number | null }[];
  timeline: { message_id: string; risk_score: number; verdict: Verdict }[];
  first_warning_message_id: string | null; reason_codes: string[]; unknowns: string[]; contradictions: string[];
  recommendations: string[]; data_provenance: string[]; safety_disclaimer: string; analyzed_at: string;
};
export type Ready = { status: string; llm_configured: boolean; ocr_available: boolean; model_status: string; provider_label: string };
export type DemoCase = { id: string; title: string; description: string; label: string; synthetic: boolean; text?: string };
export type Ocr = { items: { source_id: string; filename: string; text: string; status: 'OK' | 'MANUAL_REQUIRED'; message: string }[]; text: string };
export type Qr = { payload: string; format: string; fields: { amount?: number; payee?: string; purpose?: string; domain?: string }; warnings: string[] };
export type Comparison = { overall_state: string; comparisons: { field: string; status: string; explanation: string }[]; disclaimer: string };

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 90000);
  try {
    const response = await fetch(`/api/v1${path}`, { ...options, signal: controller.signal, cache: 'no-store' });
    const body = await response.json().catch(() => null);
    if (!response.ok) throw new Error(body?.error?.message || (response.status === 429 ? 'Bạn đã gửi quá nhiều yêu cầu. Vui lòng thử lại sau một phút.' : 'Không thể xử lý yêu cầu. Vui lòng kiểm tra dữ liệu và thử lại.'));
    return body as T;
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') throw new Error('Đã hết thời gian chờ. Nội dung vẫn ở đây; bạn có thể thử lại.');
    if (error instanceof TypeError) throw new Error('Chưa kết nối được máy chủ. Nội dung vẫn ở đây; vui lòng thử lại.');
    throw error;
  } finally { clearTimeout(timeout); }
}
export const json = (value: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value) });
export const verdictText: Record<Verdict, string> = {
  HIGH_CONCERN: 'Nên dừng và xác minh', CAUTION: 'Có dấu hiệu cần lưu ý',
  LOW_OBSERVED_RISK: 'Ít dấu hiệu rủi ro quan sát được', INSUFFICIENT_EVIDENCE: 'Chưa đủ thông tin để đánh giá',
};
export const labels: Record<string, string> = {
  CONTACT: 'Tiếp cận', TRUST_BUILDING: 'Tạo niềm tin', COMMITMENT: 'Tăng cam kết', SENSITIVE_REQUEST: 'Yêu cầu nhạy cảm', PRESSURE: 'Gây áp lực', UNKNOWN: 'Chưa xác định',
  USER: 'Bạn', OTHER: 'Người đối thoại', SEND_MONEY: 'Chuyển tiền', DEPOSIT: 'Đặt cọc', SHARE_OTP: 'Chia sẻ mã OTP', SHARE_CREDENTIALS: 'Chia sẻ thông tin đăng nhập', INSTALL_APP: 'Cài ứng dụng', REMOTE_ACCESS: 'Cấp quyền điều khiển', OPEN_LINK: 'Mở đường dẫn', NONE: 'Chưa thấy yêu cầu',
  EXPLICIT: 'Yêu cầu rõ ràng', IMPLIED: 'Yêu cầu gián tiếp', NOT_OBSERVED: 'Chưa quan sát được',
  SENSITIVE_PAYMENT_REQUEST: 'Yêu cầu thanh toán nhạy cảm', LINK_REQUEST: 'Yêu cầu mở liên kết', AUTHORITY_IMPERSONATION: 'Viện dẫn thẩm quyền', UNREALISTIC_REWARD: 'Hứa hẹn bất thường', UPFRONT_PAYMENT_REQUIREMENT: 'Yêu cầu trả tiền trước', URGENCY_PRESSURE: 'Áp lực thời gian', SECRECY_OR_ISOLATION: 'Yêu cầu giữ bí mật', PROGRESSIVE_COMMITMENT: 'Cam kết tăng dần', CREDENTIAL_OR_OTP_REQUEST: 'Yêu cầu thông tin bí mật', REMOTE_ACCESS_REQUEST: 'Yêu cầu quyền truy cập', CHANNEL_SWITCHING: 'Chuyển kênh liên lạc', CONTEXT_PAYMENT_MISMATCH: 'Mục đích thanh toán mâu thuẫn', IDENTITY_VERIFICATION_GAP: 'Danh tính chưa được xác minh', PAYEE_CHANGE: 'Thay đổi người nhận', BENIGN_CONTEXT: 'Bối cảnh ít đáng ngại',
  STRONG: 'Rõ trong ngữ cảnh', MODERATE: 'Cần xem ngữ cảnh', WEAK: 'Dấu hiệu yếu',
  MATCH: 'Không thấy mâu thuẫn', MISMATCH: 'Có điểm khác biệt', UNKNOWN_FIELD: 'Chưa có dữ liệu', amount: 'Số tiền', payee: 'Người nhận', purpose: 'Nội dung thanh toán', domain: 'Tên miền',
  USER_TEXT: 'Hội thoại bạn cung cấp', OCR: 'Văn bản trích xuất từ ảnh', SYNTHETIC_CASE: 'Tình huống giả lập', MODEL_INFERENCE: 'Diễn giải của mô hình', QR_DECODED: 'Dữ liệu QR đã giải mã',
};
export const label = (key: string) => labels[key] || 'Thông tin bổ sung';
export const money = (amount: number) => new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
export function validateFiles(files: File[], maximum = 5): string | null {
  if (files.length > maximum) return `Chỉ chọn tối đa ${maximum} ảnh mỗi lần.`;
  if (files.some(file => !['image/png', 'image/jpeg', 'image/webp'].includes(file.type))) return 'Vui lòng chọn ảnh PNG, JPG hoặc WebP. Không hỗ trợ định dạng này.';
  if (files.some(file => file.size > 5 * 1024 * 1024)) return 'Mỗi ảnh cần nhỏ hơn hoặc bằng 5 MB.';
  return null;
}

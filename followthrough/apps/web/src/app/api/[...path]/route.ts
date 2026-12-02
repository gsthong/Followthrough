import { NextRequest, NextResponse } from 'next/server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
const backend = () => (process.env.BACKEND_URL || 'http://127.0.0.1:8100').replace(/\/$/, '');
const failure = (status: number, code: string, message: string) => NextResponse.json({ error: { code, message, request_id: 'web-proxy', retryable: status >= 500 } }, { status, headers: { 'Cache-Control': 'no-store' } });
async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  if (path.some((part, index) => !/^[a-zA-Z0-9_-]+$/.test(part) && !(request.method === 'GET' && ((path.length === 4 && path[0] === 'v1' && path[1] === 'sources' && index === 3 && part === 'minutes.md') || (path.length === 4 && path[0] === 'v1' && path[1] === 'projects' && index === 3 && part === 'handover.md') || (path.length === 2 && path[0] === 'v1' && index === 1 && part === 'calendar.ics')))) || !((path[0] === 'v1' && path.length > 1) || (path.length === 1 && ['health', 'ready'].includes(path[0])))) return failure(404, 'NOT_FOUND', 'Không tìm thấy chức năng này.');
  const unsafe = !['GET', 'HEAD'].includes(request.method);
  const origin = request.headers.get('origin');
  const expectedOrigin = process.env.APP_BASE_URL ? new URL(process.env.APP_BASE_URL).origin : request.nextUrl.origin;
  if (unsafe && origin && origin !== expectedOrigin) return failure(403, 'ORIGIN_REJECTED', 'Yêu cầu không đến từ không gian hiện tại.');
  const joined = path.join('/'); const sse = joined === 'v1/events/stream' && request.method === 'GET'; const sessionDays = joined === 'v1/sessions/demo' ? 1 : ['v1/workspaces/public', 'v1/join', 'v1/rejoin'].includes(joined) ? 7 : 0; const login = sessionDays > 0 && request.method === 'POST'; const logout = joined === 'v1/session/logout';
  const token = request.cookies.get('ft_session')?.value;
  if (path[0] === 'v1' && !login && !token) return failure(401, 'SESSION_REQUIRED', 'Phiên đã kết thúc. Hãy mở lại không gian dùng thử.');
  const headers = new Headers(); if (token) headers.set('Authorization', `Bearer ${token}`); if (sse) headers.set('Accept', 'text/event-stream');
  // Caddy sets X-Forwarded-For to the visitor address; the API trusts this only from loopback for per-visitor limits.
  const visitor = request.headers.get('x-forwarded-for')?.split(',').pop()?.trim(); if (visitor) headers.set('X-FT-Client-IP', visitor);
  if (request.headers.get('content-type')) headers.set('Content-Type', request.headers.get('content-type')!);
  const audio = joined === 'v1/meetings/audio';
  const ocr = joined === 'v1/capture/ocr';
  const limit = audio ? 16 * 1024 * 1024 : ocr ? 6 * 1024 * 1024 : 128 * 1024;
  const limitMessage = audio ? 'Tệp và biểu mẫu vượt giới hạn 16 MB.' : ocr ? 'Ảnh chụp vượt giới hạn 6 MB.' : 'Nội dung vượt giới hạn 128 KB.';
  let body: Uint8Array | undefined;
  if (unsafe) {
    const declared = Number(request.headers.get('content-length') || '0');
    if (!Number.isFinite(declared) || declared > limit || declared < 0) return failure(413, 'TOO_LARGE', limitMessage);
    const chunks: Uint8Array[] = []; let size = 0; const reader = request.body?.getReader();
    if (reader) { while (true) { const item = await reader.read(); if (item.done) break; size += item.value.byteLength; if (size > limit) { await reader.cancel(); return failure(413, 'TOO_LARGE', limitMessage); } chunks.push(item.value); } }
    if (size) { body = new Uint8Array(size); let offset = 0; for (const chunk of chunks) { body.set(chunk, offset); offset += chunk.length; } }
  }
  try {
    const upstream = await fetch(`${backend()}/${joined}${request.nextUrl.search}`, { method: request.method, headers, body: body as BodyInit | undefined, cache: 'no-store', signal: sse ? request.signal : AbortSignal.timeout(audio || ocr ? 100000 : joined === 'v1/assistant/ask' ? 85000 : 50000), redirect: 'error' });
    if (sse && upstream.ok && upstream.body) {
      return new NextResponse(upstream.body, {
        status: upstream.status,
        headers: {
          'Content-Type': upstream.headers.get('content-type') || 'text/event-stream; charset=utf-8',
          'Cache-Control': 'no-cache, no-transform',
          'X-Accel-Buffering': 'no',
        },
      });
    }
    const text = await upstream.text(); let response: NextResponse;
    if (login && upstream.ok) {
      const data = JSON.parse(text); const sessionToken = data.token;
      if (typeof sessionToken !== 'string' || !sessionToken) return failure(502, 'INVALID_SESSION', 'Máy chủ chưa cấp được phiên hợp lệ.');
      delete data.token; response = NextResponse.json(data, { status: upstream.status });
      response.cookies.set('ft_session', sessionToken, { httpOnly: true, sameSite: 'lax', secure: process.env.NODE_ENV === 'production', path: '/', maxAge: 60 * 60 * 24 * sessionDays });
    } else {
      const contentType = upstream.headers.get('content-type') || 'application/json';
      const outHeaders: Record<string, string> = { 'Content-Type': contentType };
      const disposition = upstream.headers.get('content-disposition');
      if (disposition) outHeaders['Content-Disposition'] = disposition;
      response = new NextResponse(upstream.status === 204 ? null : text, { status: upstream.status, headers: outHeaders });
    }
    if (logout || upstream.status === 401) response.cookies.set('ft_session', '', { httpOnly: true, sameSite: 'lax', secure: process.env.NODE_ENV === 'production', path: '/', maxAge: 0 });
    response.headers.set('Cache-Control', 'no-store'); return response;
  } catch { return failure(502, 'BACKEND_UNAVAILABLE', 'Chưa kết nối được máy chủ. Bạn có thể thử lại; nội dung chưa gửi vẫn ở đây.'); }
}
export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };

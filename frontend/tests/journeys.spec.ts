import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';

const highText = 'Bạn: Mình muốn tìm việc làm thêm.\nNgười khác: Việc nhẹ lương cao, cam kết lợi nhuận 30% mỗi ngày.\nBạn: Mình cần làm gì?\nNgười khác: Em phải chuyển trước 500.000đ để mở nhiệm vụ và nhận hoa hồng.\nNgười khác: Chỉ còn 10 phút, không được nói với ai.\nBạn: Mình muốn xác minh trước.\nNgười khác: Gửi mã OTP cho anh để kích hoạt tài khoản.';
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64');
async function noOverflow(page: import('@playwright/test').Page) { expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy(); }
async function analyze(page: import('@playwright/test').Page, text: string) {
  await page.goto('/analyze'); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill(text);
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Phân tích hội thoại' }).click();
  await expect(page).toHaveURL(/\/results\//); await expect(page.getByRole('heading', { name: 'Dấu hiệu & bằng chứng' })).toBeVisible();
}

test('landing → synthetic demo → real API result with exact source evidence', async ({ page }, testInfo) => {
  await page.goto('/'); await noOverflow(page);
  await mkdir('artifacts', { recursive: true });
  if (testInfo.project.name === 'desktop') await page.screenshot({ path: 'artifacts/landing-desktop.png', fullPage: true });
  await page.getByRole('link', { name: 'Khám phá qua ví dụ' }).click();
  await expect(page.getByText('Tất cả tình huống dưới đây là giả lập.')).toBeVisible();
  await page.getByRole('button', { name: 'Xem & kiểm tra tình huống' }).first().click();
  await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).not.toHaveValue('');
  await expect(page.getByRole('button', { name: 'Phân tích hội thoại' })).toBeDisabled();
  await expect(page.getByText('Văn bản sẽ được gửi tới máy chủ;', { exact: false })).toBeVisible();
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Phân tích hội thoại' }).click();
  await expect(page).toHaveURL(/\/results\//);
  await expect(page.getByText('Không phải xác suất lừa đảo.', { exact: true })).toBeVisible();
  const evidence = page.locator('.evidence-card').first(); await expect(evidence).toBeVisible();
  const quote = (await evidence.locator('blockquote').innerText()).slice(1, -1);
  await evidence.click(); await expect(page.locator('.source-message.highlighted')).toContainText(quote);
  await expect(page.locator('.source-message.highlighted mark')).toHaveText(quote);
  await noOverflow(page);
  if (testInfo.project.name === 'mobile') { await page.evaluate(() => window.scrollTo(0, 0)); await page.screenshot({ path: 'artifacts/result-mobile.png', fullPage: true }); }
  expect(await page.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length }))).toEqual({ local: 0, session: 0 });
});

test('manual paste, speaker review, result reset and refresh are memory-only', async ({ page }) => {
  await page.goto('/analyze'); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill(highText);
  await expect(page.getByRole('button', { name: 'Kiểm tra người nói' })).toBeDisabled();
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Kiểm tra người nói' }).click();
  await expect(page.getByLabel('Người nói tin 1', { exact: true })).toBeVisible();
  await page.getByLabel('Người nói tin 1', { exact: true }).selectOption('USER');
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Phân tích hội thoại' }).click();
  await expect(page).toHaveURL(/\/results\//); await expect(page.getByText('RULE_ONLY_FALLBACK — Phân tích giới hạn bằng quy tắc.', { exact: true })).toBeVisible();
  await page.reload(); await expect(page.getByRole('heading', { name: 'Kết quả chỉ ở trong phiên này.' })).toBeVisible();
  await page.getByRole('link', { name: 'Bắt đầu kiểm tra mới' }).click();
  await page.getByLabel('Hội thoại của bạn', { exact: true }).fill('Nội dung cần xóa'); await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Xóa phiên' }).click();
  await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).toHaveValue(''); await expect(page.getByRole('checkbox')).not.toBeChecked();
});

test('OCR images reorder, manual fallback and reset', async ({ page }) => {
  // Deliberately controlled OCR unavailable response; analysis below still uses the real backend.
  await page.route('**/api/v1/ocr/extract', route => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [{ source_id: 's1', filename: 'hai.png', text: '', status: 'MANUAL_REQUIRED', message: 'OCR chưa khả dụng. Vui lòng nhập nội dung bằng tay.' }], text: '' }) }));
  await page.goto('/analyze'); await page.getByRole('tab', { name: 'Tải ảnh chụp' }).click();
  await page.locator('input[type=file]').setInputFiles([{ name: 'mot.png', mimeType: 'image/png', buffer: png }, { name: 'hai.png', mimeType: 'image/png', buffer: png }]);
  await expect(page.locator('.file-list li').first()).toContainText('mot.png'); await page.getByRole('button', { name: 'Đưa ảnh 2 lên' }).click();
  await expect(page.locator('.file-list li').first()).toContainText('hai.png');
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Trích xuất theo thứ tự ảnh' }).click();
  await expect(page.getByText('Ảnh 1: Cần nhập hoặc sửa thủ công')).toBeVisible();
  await page.getByLabel('Văn bản từ ảnh — kiểm tra và chỉnh sửa').fill(highText); await page.getByRole('button', { name: 'Phân tích hội thoại' }).click();
  await expect(page).toHaveURL(/\/results\//); await noOverflow(page);
  await page.getByRole('button', { name: 'Xóa phiên' }).click(); await page.getByRole('tab', { name: 'Tải ảnh chụp' }).click();
  await expect(page.locator('.file-list li')).toHaveCount(0); await expect(page.getByLabel('Văn bản từ ảnh — kiểm tra và chỉnh sửa')).toHaveValue('');
});

test('invalid file and rate-limit errors preserve input and allow retry', async ({ page }) => {
  await page.goto('/analyze'); await page.getByRole('tab', { name: 'Tải ảnh chụp' }).click();
  await page.locator('input[type=file]').setInputFiles({ name: 'bad.txt', mimeType: 'text/plain', buffer: Buffer.from('not image') });
  await expect(page.locator('.error-box[role=alert]')).toContainText('Vui lòng chọn ảnh PNG, JPG hoặc WebP');
  await page.getByRole('tab', { name: 'Dán hội thoại' }).click(); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill(highText); await page.getByRole('checkbox').check();
  await page.route('**/api/v1/analysis', route => route.fulfill({ status: 429, contentType: 'application/json', body: JSON.stringify({ error: { code: 'RATE_LIMIT', message: 'Đã đạt giới hạn. Hãy thử lại sau.', request_id: 'synthetic', retryable: true } }) }), { times: 1 });
  await page.getByRole('button', { name: 'Phân tích hội thoại' }).click(); await expect(page.locator('.error-box[role=alert]')).toContainText('Đã đạt giới hạn. Hãy thử lại sau.');
  await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).toHaveValue(highText);
  await page.getByRole('button', { name: 'Phân tích hội thoại' }).click(); await expect(page).toHaveURL(/\/results\//);
});

test('benign urgent payment is not automatically high concern; ambiguous abstains', async ({ page }) => {
  await analyze(page, 'Bạn: Mẹ ơi con đặt sách ở hiệu sách quen.\nNgười khác: Chuyển khoản gấp 200.000đ giúp mẹ nhé, hóa đơn như mọi lần.\nBạn: Con sẽ gọi số quen để xác nhận trước khi chuyển.');
  await expect(page.locator('.result-summary.high_concern')).toHaveCount(0);
  await analyze(page, 'Bạn: Phòng còn không?\nNgười khác: Còn nhé.\nBạn: Cần cọc bao nhiêu?');
  await expect(page.locator('.result-summary.insufficient_evidence h1')).toContainText('Chưa đủ thông tin để đánh giá');
});

test('real OCR upload returns editable text or explicit manual recovery', async ({ page }) => {
  await page.goto('/analyze'); await page.getByRole('tab', { name: 'Tải ảnh chụp' }).click();
  await page.locator('input[type=file]').setInputFiles(path.resolve('tests/fixtures/synthetic-url-qr.png'));
  await expect(page.getByRole('button', { name: 'Trích xuất theo thứ tự ảnh' })).toBeDisabled();
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Trích xuất theo thứ tự ảnh' }).click();
  await expect(page.locator('.ocr-status')).toBeVisible();
  await page.getByLabel('Văn bản từ ảnh — kiểm tra và chỉnh sửa').fill(highText);
  await page.getByRole('button', { name: 'Phân tích hội thoại' }).click(); await expect(page).toHaveURL(/\/results\//);
  await noOverflow(page);
});

test('real QR decode remains read-only and unknown fields stay unknown', async ({ page }) => {
  const externalRequests: string[] = []; page.on('request', request => { if (request.url().includes('example.invalid')) externalRequests.push(request.url()); });
  await analyze(page, highText);
  await page.locator('.qr-panel input[type=file]').setInputFiles(path.resolve('tests/fixtures/synthetic-url-qr.png'));
  await expect(page.locator('.qr-fields')).toContainText('example.invalid');
  await expect(page.locator('.qr-fields')).toContainText('Không có dữ liệu trong QR');
  await page.getByLabel('Số tiền dự kiến (đồng)').fill('500000');
  await page.getByRole('button', { name: 'Đối chiếu dữ liệu' }).click();
  await expect(page.locator('.comparison-result')).toBeVisible();
  await expect(page.locator('.comparison-result')).toContainText('Chưa đủ dữ liệu để đối chiếu');
  await expect(page.locator('.qr-safety')).toContainText('không có nghĩa giao dịch an toàn');
  expect(externalRequests).toEqual([]); await noOverflow(page);
});

test('privacy and about are readable without horizontal overflow or third-party assets', async ({ page }) => {
  const thirdParty: string[] = []; page.on('request', request => { if (!request.url().startsWith('http://127.0.0.1') && !request.url().startsWith('http://localhost')) thirdParty.push(request.url()); });
  for (const path of ['/privacy', '/about', '/demo', '/analyze']) { await page.goto(path); await noOverflow(page); await expect(page.locator('h1')).toBeVisible(); }
  await page.keyboard.press('Tab'); await expect(page.locator(':focus')).toBeVisible(); expect(thirdParty).toEqual([]);
});

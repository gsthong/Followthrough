import { test, expect } from '@playwright/test';
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64');
// Deliberate transport fixtures: these verify client request isolation, NOT backend/AI behavior.
const result = {
  case_id: 'synthetic-ui-isolation', verdict: 'INSUFFICIENT_EVIDENCE', risk_score: 0, summary_vi: 'Tình huống giả lập để kiểm tra giao diện.', model_status: 'RULE_ONLY_FALLBACK', model_notice: 'Bản đáp ứng giả lập trong kiểm thử giao diện.',
  messages: [{ message_id: 'm1', speaker: 'USER', text: 'Tình huống giả lập.' }], evidence: [], stages: [], sensitive_actions: [], timeline: [{ message_id: 'm1', risk_score: 0, verdict: 'INSUFFICIENT_EVIDENCE' }], first_warning_message_id: null, reason_codes: [], unknowns: ['Chưa biết người nhận'], contradictions: [], recommendations: ['Xác minh qua kênh độc lập.'], data_provenance: ['SYNTHETIC_CASE'], safety_disclaimer: 'Không phải kết luận phạm pháp.', analyzed_at: '2026-11-23T00:00:00Z',
};

test('private normalize text cannot leave browser before consent', async ({ page }) => {
  let normalizeCalls = 0;
  await page.route('**/api/v1/conversations/normalize', route => { normalizeCalls++; expect(route.request().postDataJSON().consent_to_process).toBe(true); return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ messages: [{ message_id: 'm1', speaker: 'USER', text: 'Riêng tư' }] }) }); });
  await page.goto('/analyze'); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill('Bạn: Riêng tư');
  await expect(page.getByRole('button', { name: 'Kiểm tra người nói' })).toBeDisabled(); expect(normalizeCalls).toBe(0);
  await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Kiểm tra người nói' }).click();
  await expect(page.getByLabel('Người nói tin 1', { exact: true })).toBeVisible(); expect(normalizeCalls).toBe(1);
});

test('pending QR comparison locks intent and edit clears previous comparison', async ({ page }) => {
  await page.route('**/api/v1/analysis', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify(result) }));
  await page.route('**/api/v1/qr/decode', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ payload: 'synthetic-read-only', format: 'QR_CODE', fields: { amount: 500000 }, warnings: [] }) }));
  let release: () => void = () => {}; const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/v1/payment-intent/check', async route => { await gate; await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ overall_state: 'NO_OBSERVED_MISMATCH', comparisons: [{ field: 'amount', status: 'MATCH', explanation: 'Số tiền giống nhau trong dữ liệu giả lập.' }], disclaimer: 'Không có nghĩa giao dịch an toàn.' }) }); });
  await page.goto('/analyze'); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill('Bạn: Tình huống giả lập.'); await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Phân tích hội thoại' }).click();
  await expect(page).toHaveURL(/\/results\//); await page.locator('.qr-panel input[type=file]').setInputFiles({ name: 'qr.png', mimeType: 'image/png', buffer: png });
  const amount = page.getByLabel('Số tiền dự kiến (đồng)'); await amount.fill('500000'); await page.getByRole('button', { name: 'Đối chiếu dữ liệu' }).click();
  await expect(amount).toBeDisabled(); await expect(page.getByLabel('Người nhận dự kiến')).toBeDisabled(); await expect(page.getByLabel('Nội dung dự kiến')).toBeDisabled();
  release(); await expect(page.getByRole('heading', { name: 'Không thấy mâu thuẫn trong dữ liệu này' })).toBeVisible();
  await amount.fill('600000'); await expect(page.locator('.comparison-result')).toHaveCount(0);
  await page.getByRole('button', { name: 'Xóa phiên' }).click(); await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).toHaveValue('');
});

test('reset during pending analysis ignores stale success', async ({ page }) => {
  let release: () => void = () => {}; const gate = new Promise<void>(resolve => { release = resolve; }); let started = false;
  await page.route('**/api/v1/analysis', async route => { started = true; await gate; await route.fulfill({ contentType: 'application/json', body: JSON.stringify(result) }); });
  await page.goto('/analyze'); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill('Bạn: Nội dung sẽ xóa'); await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Phân tích hội thoại' }).click();
  await expect.poll(() => started).toBe(true); await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).toBeDisabled();
  await page.getByRole('button', { name: 'Xóa phiên' }).click(); release();
  await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).toHaveValue(''); await expect(page.getByRole('checkbox')).not.toBeChecked();
  await expect(page).toHaveURL(/\/analyze$/); await expect(page.getByRole('button', { name: 'Phân tích hội thoại' })).toBeDisabled();
});

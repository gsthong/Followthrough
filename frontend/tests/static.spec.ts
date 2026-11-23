import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

test('static landing screenshot, responsive routes, consent and file validation', async ({ page }, info) => {
  await page.goto('/'); await expect(page.getByRole('heading', { level: 1 })).toContainText('Đừng để sự');
  await mkdir('artifacts', { recursive: true });
  if (info.project.name === 'desktop') await page.screenshot({ path: 'artifacts/landing-desktop.png', fullPage: true });
  for (const route of ['/', '/about', '/privacy', '/analyze', '/demo']) {
    await page.goto(route); expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
  await page.goto('/analyze'); await page.getByLabel('Hội thoại của bạn', { exact: true }).fill('Bạn: Tôi muốn xác minh thông tin.');
  await expect(page.getByRole('button', { name: 'Phân tích hội thoại' })).toBeDisabled();
  await page.getByRole('checkbox').check(); await expect(page.getByRole('button', { name: 'Phân tích hội thoại' })).toBeEnabled();
  await page.getByRole('tab', { name: 'Tải ảnh chụp' }).click();
  await page.locator('input[type=file]').setInputFiles({ name: 'invalid.svg', mimeType: 'image/svg+xml', buffer: Buffer.from('<svg></svg>') });
  await expect(page.locator('.error-box[role=alert]')).toContainText('Vui lòng chọn ảnh PNG, JPG hoặc WebP');
  await page.getByRole('button', { name: 'Xóa phiên' }).click(); await expect(page.getByRole('checkbox')).not.toBeChecked();
  await expect(page.getByLabel('Hội thoại của bạn', { exact: true })).toHaveValue('');
  await page.goto('/results/missing'); await expect(page.getByRole('heading', { name: 'Kết quả chỉ ở trong phiên này.' })).toBeVisible();
  await page.keyboard.press('Tab'); await expect(page.locator(':focus')).toBeVisible();
});

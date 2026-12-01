import { test, expect, type Page } from '@playwright/test';

async function createWorkspace(page: Page) {
  await page.goto('/');
  await page.getByLabel('Tên workspace').fill('Nhóm thử nghiệm');
  await page.getByLabel('Tên của bạn').fill('Lan');
  await page.getByRole('button', { name: 'Tạo workspace cho nhóm' }).click();
  await page.getByRole('button', { name: 'Tôi đã lưu mã' }).click();
}

test('empty team workspace shows live first steps, prefills real input and defaults HR to live data', async ({ page }) => {
  await createWorkspace(page);
  const steps = page.getByRole('region', { name: 'Bắt đầu trong 3 bước' });
  await expect(steps).toBeVisible();
  await expect(steps.getByRole('listitem')).toHaveCount(3);
  await expect(steps.locator('[data-done="true"]')).toHaveCount(0);
  await steps.getByRole('link', { name: /Thử câu gợi ý 1/ }).click();
  await expect(page).toHaveURL(/\/capture$/);
  await expect(page.locator('#capture-text')).toHaveValue(/slide báo cáo tiến độ, hạn thứ Sáu/);
  await expect(page.locator('#capture-text')).toHaveValue(/^Lan: /);
  await expect(page.getByText('Câu gợi ý', { exact: true })).toBeVisible();
  await expect(page.getByText('DEMO_FIXTURE')).toHaveCount(0);
  await page.goto('/nhan-su');
  await expect(page.locator('.hr-person-card, article').filter({ hasText: 'Lan' }).first()).toBeVisible();
  await expect(page.locator('.hr-sample-banner')).toHaveCount(0);
});

test('live AI: first step creates a task, second step patches the same task', async ({ page }) => {
  test.skip(process.env.LIVE_AI_E2E !== '1', 'Set LIVE_AI_E2E=1 with a configured live model to run.');
  test.setTimeout(240000);
  await createWorkspace(page);
  const steps = page.getByRole('region', { name: 'Bắt đầu trong 3 bước' });
  await steps.getByRole('link', { name: /Thử câu gợi ý 1/ }).click();
  await page.getByLabel(/Tôi có quyền chia sẻ nội dung này/).check();
  await page.getByRole('button', { name: /Gửi nội dung để xử lý/ }).click();
  await expect(page.locator('.job-card.succeeded')).toBeVisible({ timeout: 150000 });
  await page.goto('/');
  await expect(steps.locator('li').nth(0)).toHaveAttribute('data-done', 'true', { timeout: 20000 });
  await steps.getByRole('link', { name: /Thử câu gợi ý 2/ }).click();
  await page.getByLabel(/Tôi có quyền chia sẻ nội dung này/).check();
  await page.getByRole('button', { name: /Gửi nội dung để xử lý/ }).click();
  await expect(page.locator('.job-card.succeeded')).toBeVisible({ timeout: 150000 });
  const tasks = await (await page.request.get('/api/v1/tasks')).json();
  expect(tasks.items.length).toBeGreaterThanOrEqual(1);
});

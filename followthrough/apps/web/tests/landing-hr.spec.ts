import { test, expect, type Page } from '@playwright/test';
// SIMULATED: no backend. Every /api call answers 401 (no session), which is what a
// first-time visitor sees. Checks public product page and HR dashboard sample source.
async function noBackend(page: Page) {
  await page.route('**/api/**', route => route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ error: { code: 'AUTH_REQUIRED', message: 'Chưa đăng nhập.' } }) }));
}
const noOverflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

test('SIMULATED product page renders without workspace chrome or session', async ({ page }) => {
  await noBackend(page);
  await page.goto('/gioi-thieu');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Đừng để việc trôi đi');
  await expect(page.locator('.sidebar')).toHaveCount(0);
  for (const id of ['cach-hoat-dong', 'vong-doi', 'tinh-huong', 'trang-thai']) await expect(page.locator(`#${id}`)).toBeVisible();
  await expect(page.locator('.lp-lifecycle li')).toHaveCount(5);
  await expect(page.getByText('DEMO_FIXTURE', { exact: false }).first()).toBeVisible();
  expect(await noOverflow(page)).toBe(true);
});

test('SIMULATED HR dashboard shows who did what and every task status from sample data', async ({ page }) => {
  await noBackend(page);
  await page.goto('/nhan-su');
  await expect(page.locator('.hr-sample-banner')).toContainText('DỮ LIỆU MẪU');
  await expect(page.getByRole('button', { name: 'Không gian hiện tại' })).toBeDisabled();
  await expect(page.locator('.hr-stats strong')).toHaveText(['5', '5', '4']);
  await expect(page.locator('.hr-person:not(.hr-unassigned)')).toHaveCount(6);
  await expect(page.locator('.hr-unassigned')).toContainText('Viết hướng dẫn cho thành viên mới');
  await page.getByRole('tab', { name: /Đã xong/ }).click();
  await expect(page.locator('.hr-row:not(.hr-head)')).toHaveCount(4);
  await page.locator('.hr-filter select').selectOption('p-an');
  await expect(page.locator('.hr-event')).toHaveCount(7);
  await expect(page.locator('.hr-event-body strong').first()).toHaveText('Nguyễn An');
  expect(await noOverflow(page)).toBe(true);
});

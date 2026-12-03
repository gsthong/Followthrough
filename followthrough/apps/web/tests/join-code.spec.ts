import { test, expect, type Page } from '@playwright/test';

const CODE = /[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}/;

test('SIMULATED personal code is preserved for new workspace then cleared on identity change',async({page})=>{
 let active=false;let identity='a';const session=()=>({workspace:{id:`w-${identity}`,name:`Workspace ${identity}`,timezone:'Asia/Ho_Chi_Minh',automation_policy:'observe'},project:{id:`p-${identity}`,name:'Dự án kiểm thử'},person:{id:`u-${identity}`,display_name:'Người thử',role:'admin'},synthetic:false});
 await page.route('**/api/**',route=>{const path=new URL(route.request().url()).pathname;if(path==='/api/v1/session'&&!active)return route.fulfill({status:401,contentType:'application/json',body:JSON.stringify({error:{code:'AUTH_REQUIRED',message:'Chưa đăng nhập.'}})});let body:unknown={items:[]};if(path==='/api/v1/workspaces/public'){active=true;body={...session(),personal_code:'ABCD-EFGH'};}else if(path==='/api/v1/session')body=session();else if(path==='/api/v1/projects')body={items:[session().project]};else if(path==='/api/ready')body={database:true,llm_configured:false,model_status:'UNAVAILABLE',worker:'SIMULATED'};else if(path==='/api/v1/briefs/today')body={due_today:[],overdue:[],waiting:[],needs_review:0,summary:'Mô phỏng'};else if(path==='/api/v1/events/stream')return route.abort();return route.fulfill({contentType:'application/json',body:JSON.stringify(body)});});
 await page.goto('/');await page.getByLabel('Tên workspace',{exact:true}).fill('Không gian mới');await page.getByLabel('Tên của bạn',{exact:true}).fill('Người thử');await page.getByRole('button',{name:'Tạo workspace cho nhóm',exact:true}).click();await expect(page.getByTestId('personal-code')).toHaveText('ABCD-EFGH');identity='b';await expect.poll(async()=>page.locator('.workspace-label strong').innerText(),{timeout:15000}).toBe('Workspace b');await expect(page.getByTestId('personal-code')).toHaveCount(0);
});

async function savedPersonalCode(page: Page) {
  const dialog = page.getByRole('dialog', { name: 'Lưu mã cá nhân này để vào lại trên máy khác' });
  await expect(dialog).toBeVisible();
  const code = (await dialog.getByTestId('personal-code').textContent())?.trim() || '';
  expect(code).toMatch(CODE);
  await dialog.getByRole('button', { name: 'Tôi đã lưu mã' }).click();
  return code;
}

test('create a workspace without login, invite a teammate, come back with a personal code', async ({ browser }) => {
  const owner = await browser.newContext();
  const a = await owner.newPage();
  await a.goto('/');
  await a.getByLabel('Tên workspace').fill('Nhóm giám khảo');
  await a.getByLabel('Tên của bạn').fill('Lan');
  await a.getByRole('button', { name: 'Tạo workspace cho nhóm' }).click();
  await savedPersonalCode(a);
  await expect(a.locator('.workspace-label strong')).toHaveText('Nhóm giám khảo');
  await expect(a.getByLabel('Đổi góc nhìn thành viên')).toHaveCount(0);
  await a.getByRole('button', { name: 'Mã mời' }).click();
  const panel = a.getByRole('dialog', { name: 'Mời người khác vào workspace' });
  const invite = (await panel.getByTestId('invite-code').textContent())?.trim() || '';
  expect(invite).toMatch(CODE);
  await panel.getByRole('button', { name: 'Đóng' }).click();

  const teammate = await browser.newContext();
  const b = await teammate.newPage();
  await b.goto(`/join/${invite}`);
  await expect(b.getByRole('heading', { name: 'Tham gia workspace' })).toBeVisible();
  await b.getByLabel('Tên của bạn').fill('Minh');
  await b.getByRole('button', { name: 'Vào workspace' }).click();
  const minhCode = await savedPersonalCode(b);
  await expect(b).toHaveURL(/\/$/);
  await expect(b.locator('.workspace-label strong')).toHaveText('Nhóm giám khảo');
  const cookie = (await teammate.cookies()).find(item => item.name === 'ft_session');
  expect(cookie?.httpOnly).toBe(true);
  expect((cookie?.expires || 0) * 1000).toBeGreaterThan(Date.now() + 6 * 24 * 3600 * 1000);

  const people = await a.request.get('/api/v1/people');
  expect((await people.json()).items.map((p: { display_name: string }) => p.display_name)).toEqual(expect.arrayContaining(['Lan', 'Minh']));

  const stranger = await browser.newContext();
  const c = await stranger.newPage();
  await c.goto(`/join/${invite}`);
  await c.getByLabel('Tên của bạn').fill('minh');
  await c.getByRole('button', { name: 'Vào workspace' }).click();
  await expect(c.locator('.error-box')).toContainText('Tên này đã có người dùng. Chọn tên khác hoặc nhập mã cá nhân.');

  const newDevice = await browser.newContext();
  const d = await newDevice.newPage();
  await d.goto('/');
  await d.getByLabel('Vào lại bằng mã cá nhân').fill(minhCode.toLowerCase());
  await d.getByRole('button', { name: 'Vào lại' }).click();
  await expect(d.locator('.workspace-label strong')).toHaveText('Nhóm giám khảo');
  await expect(d.locator('.profile-avatar')).toHaveAttribute('title', /Minh/);

  const wrong = await browser.newContext();
  const e = await wrong.newPage();
  await e.goto('/join/ZZZZ-ZZZZ');
  await e.getByLabel('Tên của bạn').fill('Hà');
  await e.getByRole('button', { name: 'Vào workspace' }).click();
  await expect(e.locator('.error-box')).toContainText('Mã mời không đúng hoặc đã hết hạn.');

  for (const context of [owner, teammate, stranger, newDevice, wrong]) await context.close();
});

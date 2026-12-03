import {test,expect,type Page} from '@playwright/test';
import {mkdir} from 'node:fs/promises';
const baseURL=process.env.PLAYWRIGHT_BASE_URL||'http://127.0.0.1:3100';
const origin=new URL(baseURL).origin;
const boot=async(page:Page)=>{await page.goto('/');await page.getByRole('button',{name:'Mở không gian dùng thử'}).click();await expect(page.getByRole('heading',{name:'Một ngày rõ việc.'})).toBeVisible();};
const navigate=async(page:Page,path:string)=>{await page.goto(path);await expect(page.locator('.workspace-label strong')).not.toHaveText('Không gian của bạn');};
const overflow=async(page:Page)=>expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
async function apiJson(page:Page,path:string,body?:unknown,method='POST'){return page.request.fetch(`/api${path}`,{method,...(body!==undefined?{data:body}:{}),headers:{Origin:origin}});}

test('private isolated session proxy and manual task lifecycle, evidence, undo',async({page},info)=>{
  await page.goto('/');await expect(page.getByRole('button',{name:'Mở không gian dùng thử'})).toBeVisible();await mkdir('artifacts',{recursive:true});if(info.project.name==='desktop')await page.screenshot({path:'artifacts/welcome-desktop.png',fullPage:true});
  const response=await page.request.post('/api/v1/sessions/demo',{data:{},headers:{Origin:origin}});expect(response.status()).toBe(201);const body=await response.json();expect(body.token).toBeUndefined();
  const cookies=await page.context().cookies();const cookie=cookies.find(item=>item.name==='ft_session');expect(cookie?.httpOnly).toBe(true);expect(cookie?.sameSite).toBe('Lax');
  await page.reload();await expect(page.getByRole('heading',{name:'Một ngày rõ việc.'})).toBeVisible();expect(await page.evaluate(()=>document.cookie.includes('ft_session'))).toBe(false);
  if(info.project.name==='desktop')await page.screenshot({path:'artifacts/today-desktop.png',fullPage:true});
  await navigate(page,'/tasks');await page.getByRole('button',{name:'Thêm công việc',exact:true}).click();
  await page.getByLabel('Tên công việc',{exact:true}).fill('Kiểm tra công việc thủ công từ trình duyệt');await page.getByLabel('Mô tả',{exact:true}).fill('Dữ liệu giả lập trong kiểm thử API thật.');await page.getByRole('button',{name:'Tạo công việc',exact:true}).click();
  const drawer=page.getByRole('dialog');await expect(drawer.getByRole('heading',{name:'Kiểm tra công việc thủ công từ trình duyệt'})).toBeVisible();const id=await drawer.getByTestId('canonical-id').innerText();
  await drawer.getByRole('button',{name:'Đánh dấu hoàn thành'}).click();await expect(drawer.locator('.drawer-title>.status-badge')).toHaveText('Hoàn thành');
  await drawer.getByRole('button',{name:'Hoàn tác',exact:true}).click();await expect(drawer.locator('.drawer-title>.status-badge')).toHaveText('Cần làm');expect(await drawer.getByTestId('canonical-id').innerText()).toBe(id);
  await drawer.getByRole('button',{name:/Lịch sử/}).click();await expect(drawer.locator('.history-event')).not.toHaveCount(0);await overflow(page);
  if(info.project.name==='mobile')await page.screenshot({path:'artifacts/task-mobile.png',fullPage:true});
  expect(await page.evaluate(()=>({local:localStorage.length,session:sessionStorage.length}))).toEqual({local:0,session:0});
});

test('exact fixture creates updates links one canonical task, review and undo',async({page})=>{
  test.setTimeout(120000);
  await boot(page);
  const session=await (await page.request.get('/api/v1/session')).json();await apiJson(page,'/v1/settings',{automation_policy:'observe'},'PATCH');
  await navigate(page,'/capture');await page.getByRole('combobox',{name:'Chọn kịch bản',exact:true}).selectOption('payment-api-lifecycle');
  const initial=await page.locator('#capture-text').inputValue();expect(initial).toContain('API thanh toán');
  const selectStep=async(index:number)=>{await page.locator('.scenario-step').nth(index).click();await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Chạy bước mẫu đã chọn'}).click();await expect(page.locator('.job-card>div:first-child>strong')).toHaveText('Đã xử lý',{timeout:45000});};
  const accept=async()=>{await navigate(page,'/inbox');const pending=page.locator('.proposal-card').filter({has:page.getByRole('button',{name:'Duyệt thay đổi'})}).first();await pending.getByRole('button',{name:'Duyệt thay đổi'}).click();await expect(page.getByRole('dialog')).toBeVisible();const id=await page.getByTestId('canonical-id').innerText();await page.getByRole('button',{name:'Đóng chi tiết'}).click();return id;};
  await selectStep(0);const id=await accept();
  for(const index of [1,2,3,4]){await navigate(page,'/capture');await page.getByRole('combobox',{name:'Chọn kịch bản',exact:true}).selectOption('payment-api-lifecycle');await selectStep(index);await navigate(page,'/inbox');await expect(page.getByRole('heading',{name:'Inbox AI',exact:true})).toBeVisible();const pending=page.getByRole('button',{name:'Duyệt thay đổi'});if(await pending.count()){const other=await accept();expect(other).toBe(id);}}
  const tasks=await (await page.request.get('/api/v1/tasks')).json();const matches=tasks.items.filter((task:{title:string})=>task.title==='Hoàn thiện tài liệu API thanh toán');expect(matches).toHaveLength(1);expect(matches[0].id).toBe(id);expect(matches[0].due_date).toBe('2026-11-29');expect(matches[0].status).toBe('done');
  const detail=await (await page.request.get(`/api/v1/tasks/${id}`)).json();expect(detail.evidence.length).toBeGreaterThanOrEqual(5);expect(detail.history.length).toBeGreaterThanOrEqual(5);expect(detail.workspace_id).toBe(session.workspace.id);
  await navigate(page,'/tasks');await page.locator(`[data-task-id="${id}"]`).click();await expect(page.getByRole('dialog').locator('.drawer-title>.status-badge')).toHaveText('Hoàn thành');await page.getByRole('button',{name:'Hoàn tác',exact:true}).click();await expect(page.getByRole('dialog').locator('.drawer-title>.status-badge')).toHaveText('Đang chờ');expect(await page.getByTestId('canonical-id').innerText()).toBe(id);
});

test('custom AI absence honest, consent required, edited fixture no longer fixture',async({page})=>{
  // Simulate only unavailable-provider recovery; never call a paid live model in default regression.
  await page.route('**/api/v1/ingest/text',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'AI_UNAVAILABLE',message:'Mô hình AI chưa được cấu hình cho lượt kiểm thử mô phỏng.',request_id:'synthetic-ui-recovery',retryable:true}})}));
  await boot(page);await navigate(page,'/capture');await page.locator('#capture-text').fill('Tôi tự nhập nội dung không thuộc mẫu.');await expect(page.getByRole('button',{name:'Gửi nội dung để xử lý'})).toBeDisabled();await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Gửi nội dung để xử lý'}).click();await expect(page.locator('.error-box')).toContainText(/AI|mô hình|cấu hình/i);
  await page.getByRole('combobox',{name:'Chọn kịch bản',exact:true}).selectOption('payment-api-lifecycle');await expect(page.locator('.fixture-indicator')).toBeVisible();await page.locator('#capture-text').fill('Nội dung mẫu đã sửa');await expect(page.locator('.fixture-indicator')).toHaveCount(0);await expect(page.getByRole('button',{name:'Gửi nội dung để xử lý'})).toBeVisible();
});

test('review rejection, stale version and workspace isolation remain explicit',async({page,browser})=>{
  await boot(page);await navigate(page,'/capture');await page.getByRole('combobox',{name:'Chọn kịch bản',exact:true}).selectOption('uncertain-request');await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Chạy bước mẫu đã chọn'}).click();await expect(page.locator('.job-card>div:first-child>strong')).toHaveText('Đã xử lý',{timeout:45000});
  await navigate(page,'/inbox');const proposal=page.locator('.proposal-card').first();await expect(proposal).toContainText('Điều cần làm rõ');await proposal.getByRole('button',{name:'Bỏ qua',exact:true}).click();await page.locator('.inbox-toolbar').getByRole('button',{name:'Đã bỏ qua',exact:true}).click();await expect(page.locator('.proposal-card')).not.toHaveCount(0);
  const tasks=await(await page.request.get('/api/v1/tasks')).json();const task=tasks.items[0];const first=await apiJson(page,`/v1/tasks/${task.id}`,{expected_version:task.version,patch:{description:'Sửa thủ công A'}},'PATCH');expect(first.status()).toBe(200);const stale=await apiJson(page,`/v1/tasks/${task.id}`,{expected_version:task.version,patch:{description:'Sửa cũ không được ghi đè'}},'PATCH');expect(stale.status()).toBe(409);
  const other=await browser.newContext();const otherResponse=await other.request.post(`${baseURL}/api/v1/sessions/demo`,{data:{},headers:{Origin:origin}});expect(otherResponse.status()).toBe(201);const forbidden=await other.request.get(`${baseURL}/api/v1/tasks/${task.id}`);expect(forbidden.status()).toBe(404);await other.close();
});

test('responsive routes and honest integrations, foreign-origin writes rejected',async({page})=>{
  await boot(page);for(const path of ['/','/tasks','/inbox','/projects','/meetings','/decisions','/integrations','/settings','/capture']){await navigate(page,path);await expect(page.locator('h1')).toBeVisible();await overflow(page);}
  const foreign=await page.request.post('/api/v1/tasks',{data:{title:'must reject'},headers:{Origin:'https://example.invalid'}});expect(foreign.status()).toBe(403);
  await navigate(page,'/integrations');const ready=await(await page.request.get('/api/ready')).json();await expect(page.getByText(ready.llm_configured?'Đã cấu hình · Chưa xác nhận kết nối':'UNAVAILABLE · Chưa có cấu hình',{exact:true})).toBeVisible();const actualIntegrations=await(await page.request.get('/api/v1/integrations')).json();for(const integration of actualIntegrations.items){const card=page.locator('.integration-card').filter({has:page.locator(`.provider-logo.${integration.provider}`)});await expect(card).toHaveCount(1);await expect(card.getByRole('heading',{level:2})).toHaveText(({asr:'Phiên âm âm thanh',slack:'Slack',trello:'Trello',telegram:'Telegram',discord:'Discord',google_calendar:'Google Calendar'} as Record<string,string>)[integration.provider]||integration.provider);await expect(card).toContainText(integration.message);if(integration.status!=='connected')await expect(card.locator('.status-badge')).not.toHaveText('Đã kết nối');}await expect(page.getByRole('button',{name:'Kết nối',exact:true})).toHaveCount(0);
  if(test.info().project.name==='mobile'){await page.getByRole('button',{name:'Mở điều hướng'}).click();await expect(page.locator('.sidebar.visible')).toBeVisible();await page.getByRole('link',{name:'Cài đặt',exact:true}).click();await expect(page.getByRole('heading',{name:'Cài đặt không gian'})).toBeVisible();}
  await page.keyboard.press('Tab');await expect(page.locator(':focus')).toBeVisible();
});

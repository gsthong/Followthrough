import {test,expect} from '@playwright/test';

test('LIVE opt-in workspace assistant answers with real model and valid source task',async({page})=>{
  test.skip(process.env.FT_LIVE_TESTS!=='1','Explicit opt-in required: makes one authorized real model call.');
  test.setTimeout(120000);
  const session=await page.request.post('/api/v1/sessions/demo',{data:{},headers:{Origin:'http://127.0.0.1:3100'}});
  expect(session.status()).toBe(201);
  const context=await session.json();
  const created=await page.request.post('/api/v1/tasks',{data:{project_id:context.project.id,title:'Gửi bản kiểm thử cho nhóm trước buổi demo',description:'Công việc hư cấu cho kiểm tra trợ lý live.',owner_id:context.person.id,due_date:'2026-12-01'},headers:{Origin:'http://127.0.0.1:3100'}});
  expect(created.status()).toBe(201);
  const task=await created.json();
  await page.goto('/assistant');
  await page.getByLabel('Câu hỏi của bạn').fill('Công việc gửi bản kiểm thử cho nhóm có hạn ngày nào? Trả lời ngắn, trích dẫn đúng mã công việc.');
  await page.getByRole('checkbox').check();
  const request=page.waitForResponse(response=>response.url().endsWith('/api/v1/assistant/ask')&&response.request().method()==='POST',{timeout:95000});
  await page.locator('form').getByRole('button',{name:/Hỏi/}).click();
  const response=await request;
  expect(response.status()).toBe(200);
  const answer=await response.json();
  expect(answer.model_status).toBe('LIVE_AI');
  expect(answer.citations.some((citation:{task_id:string})=>citation.task_id===task.id)).toBe(true);
  expect(answer.answer).toMatch(/01\/12|1\/12|2026-12-01/);
  await expect(page.locator('.assistant-answer')).toBeVisible();
  await page.screenshot({path:'artifacts/assistant-live-desktop.png',fullPage:true});
});

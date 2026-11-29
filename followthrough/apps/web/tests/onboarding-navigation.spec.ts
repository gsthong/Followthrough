import{test,expect}from'@playwright/test';
// Actual local API for fresh navigation/task creation. Only explicit quota failure is simulated.
async function nav(page:import('@playwright/test').Page,name:string){if(test.info().project.name==='mobile')await page.getByRole('button',{name:'Mở điều hướng'}).click();await page.getByRole('navigation',{name:'Điều hướng chính'}).getByRole('link',{name,exact:true}).click();}
test('fresh navigation creates isolated session and opens intended tab, then manual task works',async({page})=>{
 const unauthorized:string[]=[];page.on('response',response=>{if(response.status()===401&&response.url().includes('/api/v1/'))unauthorized.push(new URL(response.url()).pathname);});
 await page.goto('/');await expect(page.getByRole('button',{name:'Mở không gian dùng thử'})).toBeVisible();expect(unauthorized.every(path=>path==='/api/v1/session')).toBe(true);
 await nav(page,'Kết nối');await expect(page).toHaveURL(/\/integrations$/);await expect(page.getByRole('heading',{name:'Nơi hội thoại gặp công việc.'})).toBeVisible();await expect(page.getByRole('button',{name:'Mở không gian dùng thử'})).toHaveCount(0);
 await nav(page,'Công việc');await page.getByRole('button',{name:'Thêm công việc',exact:true}).click();await page.getByLabel('Tên công việc',{exact:true}).fill('Kiểm thử điều hướng phiên mới');await page.getByRole('button',{name:'Tạo công việc',exact:true}).click();await expect(page.getByRole('dialog').getByRole('heading',{name:'Kiểm thử điều hướng phiên mới'})).toBeVisible();
});
test('direct unauthenticated deep link explains destination and preserves it after start',async({page})=>{
 await page.goto('/projects');await expect(page.getByRole('heading',{level:1})).toContainText('Mở không gian để dùng');await expect(page.getByRole('heading',{level:1})).toContainText('Dự án');await page.getByRole('button',{name:'Mở không gian dùng thử'}).click();await expect(page).toHaveURL(/\/projects$/);await expect(page.getByRole('heading',{name:'Dự án',exact:true})).toBeVisible();
});
test('SIMULATED quota failure stays visible and retry opens actual intended screen',async({page})=>{
 await page.route('**/api/v1/sessions/demo',route=>route.fulfill({status:429,contentType:'application/json',body:JSON.stringify({error:{code:'RATE_LIMIT',message:'Giới hạn phiên kiểm thử mô phỏng. Hãy thử lại.',retryable:true}})}),{times:1});
 await page.goto('/');await expect(page.getByRole('button',{name:'Mở không gian dùng thử'})).toBeVisible();await nav(page,'Kết nối');await expect(page.locator('.global-error')).toContainText('Giới hạn phiên kiểm thử mô phỏng');await expect(page).not.toHaveURL(/\/integrations$/);await nav(page,'Kết nối');await expect(page).toHaveURL(/\/integrations$/);await expect(page.getByRole('heading',{name:'Nơi hội thoại gặp công việc.'})).toBeVisible();
});

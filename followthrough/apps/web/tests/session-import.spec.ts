import{test,expect}from'@playwright/test';
test('existing issued session import validates upstream and keeps token HttpOnly',async({page,request})=>{
  // Obtain synthetic bearer only in test process; never print token or persist fixture credential.
  const issued=await request.post('http://127.0.0.1:8100/v1/sessions/demo',{data:{}});expect(issued.status()).toBe(201);const{token}=await issued.json();
  await page.goto('/');await page.getByRole('button',{name:'Mở không gian riêng'}).click();
  await page.getByLabel('Mã phiên không gian',{exact:true}).fill('invalid_token_that_is_long_enough_1234567890');await page.getByRole('button',{name:'Xác minh và mở không gian'}).click();await expect(page.locator('.session-import-form .error-box')).toContainText('không hợp lệ hoặc đã hết hạn');await expect(page.getByLabel('Mã phiên không gian',{exact:true})).toHaveValue('');
  await page.getByLabel('Mã phiên không gian',{exact:true}).fill(token);const responsePromise=page.waitForResponse(response=>response.url().endsWith('/api/session/import'));await page.getByRole('button',{name:'Xác minh và mở không gian'}).click();const response=await responsePromise;expect(response.status()).toBe(200);expect((await response.json()).token).toBeUndefined();await expect(page.getByRole('heading',{name:'Một ngày rõ việc.'})).toBeVisible();
  const cookie=(await page.context().cookies()).find(cookie=>cookie.name==='ft_session');expect(cookie?.httpOnly).toBe(true);expect(cookie?.secure).toBe(true);expect(await page.evaluate(()=>document.cookie.includes('ft_session'))).toBe(false);expect(await page.evaluate(()=>({local:localStorage.length,session:sessionStorage.length}))).toEqual({local:0,session:0});
  const foreign=await page.request.post('/api/session/import',{data:{token},headers:{Origin:'https://example.invalid'}});expect(foreign.status()).toBe(403);
});

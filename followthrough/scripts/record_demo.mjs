#!/usr/bin/env node
/** Actual browser recording only. No route mocks, inserted frames, speed changes or provider secrets. */
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {mkdir,copyFile,writeFile} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const require=createRequire(path.join(root,'apps/web/package.json'));
const{chromium}=require('@playwright/test');
const baseURL=process.env.DEMO_BASE_URL||'http://127.0.0.1:3100';
const audioFile=process.env.DEMO_AUDIO_FILE||'/tmp/followthrough-public-jfk-release.wav';
const localVerified=process.argv.includes('--record-local-verified');
const execute=process.argv.includes('--run-authorized-live')||localVerified;
if(!execute){console.log('Ready only. After lead signal use --record-local-verified for actual CPU ASR + labeled fixture workflow, or --run-authorized-live for separately authorized live inference. DEMO_AUDIO_FILE selects the approved public sample.');process.exit(0);}
const target=new URL(baseURL);if(!['127.0.0.1','localhost'].includes(target.hostname))throw new Error('Recording restricted to explicitly authorized local product URL.');
const run=path.join(root,'submission','recordings',new Date().toISOString().replace(/[:.]/g,'-'));
await mkdir(run,{recursive:true});
const browser=await chromium.launch({headless:true});
const context=await browser.newContext({viewport:{width:1440,height:1000},recordVideo:{dir:run,size:{width:1440,height:1000}},reducedMotion:'reduce'});
const page=await context.newPage();const video=page.video();
const started=Date.now();const marks=[];const requests={capture:0,assistant:0};let completed=false;let safeFailure=null;
const elapsed=()=>Date.now()-started;
const remaining=()=>Math.max(1000,165000-elapsed());
const mark=(caption)=>marks.push({at_ms:elapsed(),caption});
const pause=async(milliseconds)=>{if(elapsed()+milliseconds>165000)throw new Error('Recording budget exhausted.');await new Promise(resolve=>setTimeout(resolve,milliseconds));};
const check=()=>{if(elapsed()>165000)throw new Error('Recording budget exhausted.');};
const visible=async(locator,timeout=10000)=>locator.waitFor({state:'visible',timeout:Math.min(timeout,remaining())});
const goto=async(route)=>{check();await page.goto(`${baseURL}${route}`,{waitUntil:'domcontentloaded',timeout:Math.min(15000,remaining())});};
const watchdog=setTimeout(()=>void context.close().catch(()=>{}),170000);
// Guard request budget only: every accepted route continues to actual product API unchanged.
await page.route('**/api/v1/ingest/**',async route=>{const fixture=route.request().postDataJSON().fixture_mode;if(++requests.capture>(localVerified?5:1)||fixture!==localVerified)return route.abort('blockedbyclient');await route.continue();});
await page.route('**/api/v1/assistant/ask',async route=>{if(localVerified||++requests.assistant>1)return route.abort('blockedbyclient');await route.continue();});
const localFlow=async()=>{
 mark('BẢN GHI QUY TRÌNH CỤC BỘ: ASR thực trên CPU; trích xuất cam kết dùng DEMO_FIXTURE cố định, không phải live LLM.');
 await goto('/');await visible(page.getByRole('button',{name:'Mở không gian dùng thử'}));await pause(3000);await page.getByRole('button',{name:'Mở không gian dùng thử'}).click();await visible(page.getByRole('heading',{name:'Một ngày rõ việc.'}));await pause(4000);
 const setting=await page.request.patch(`${baseURL}/api/v1/settings`,{data:{automation_policy:'observe'},headers:{Origin:target.origin}});if(!setting.ok())throw new Error('Cannot enable review policy.');
 await goto('/capture');await page.getByRole('tab',{name:'Biên bản cuộc họp'}).click();
 const status=await page.request.get(`${baseURL}/api/v1/audio/status`);if(!status.ok()||!(await status.json()).configured)throw new Error('Actual local ASR is not configured.');
 await page.locator('.audio-capture').scrollIntoViewIfNeeded();await page.locator('.audio-consents input').nth(0).check();await page.locator('.audio-consents input').nth(1).check();await page.getByLabel('Tệp âm thanh',{exact:true}).setInputFiles(audioFile);mark('Âm thanh mẫu công khai JFK, không phải ghi âm cuộc họp riêng. Upload và phiên âm CPU thực; bản chép lời chưa tạo công việc.');await pause(3000);
 const asrResponse=page.waitForResponse(response=>response.url().endsWith('/api/v1/meetings/audio'),{timeout:Math.min(35000,remaining())});await page.getByRole('button',{name:'Gửi phiên âm',exact:true}).click();const asr=await asrResponse;if(!asr.ok())throw new Error('Actual CPU ASR upload failed.');const transcript=await asr.json();if(transcript.model_status!=='LIVE_ASR'||transcript.ingested!==false||!transcript.text?.trim())throw new Error('Actual ASR did not return editable transcript.');await visible(page.locator('.audio-notice'));await page.locator('#capture-text').scrollIntoViewIfNeeded();await pause(5000);
 mark('Tách biệt: văn bản ASR thực ở trên; phần tiếp theo chọn kịch bản giả lập cố định DEMO_FIXTURE để chứng minh vòng đời công việc, không gọi LLM.');
 let canonical=null;
 for(let index=0;index<5;index++){
   await goto('/capture');await page.getByRole('combobox',{name:'Chọn kịch bản',exact:true}).selectOption('payment-api-lifecycle');await page.locator('.scenario-step').nth(index).click();await page.locator('.fixture-indicator').scrollIntoViewIfNeeded();await visible(page.locator('.fixture-indicator'));await pause(1800);await page.locator('.capture-editor>.consent-box input').check();await page.getByRole('button',{name:'Chạy bước mẫu đã chọn'}).click();
   await page.locator('.job-card>div:first-child>strong').filter({hasText:'Đã xử lý'}).waitFor({state:'visible',timeout:Math.min(12000,remaining())});await goto('/inbox');await visible(page.getByRole('heading',{name:'Inbox AI',exact:true}));
   const pending=page.locator('.proposal-card').filter({has:page.getByRole('button',{name:'Duyệt thay đổi'})}).first();
   if(await pending.count()){await pending.scrollIntoViewIfNeeded();await pause(1800);await pending.getByRole('button',{name:'Duyệt thay đổi'}).click();await visible(page.getByRole('dialog'));const id=await page.getByTestId('canonical-id').innerText();if(canonical&&id!==canonical)throw new Error('Fixture lifecycle changed canonical task ID.');canonical=id;await pause(1500);await page.getByRole('button',{name:'Đóng chi tiết'}).click();}
   mark(`Bước ${index+1}/5 đã qua API/worker thật với DEMO_FIXTURE; chưa kết nối ứng dụng nhắn tin bên ngoài.`);
 }
 if(!canonical)throw new Error('No canonical fixture task created.');
 await goto('/tasks');await page.locator(`[data-task-id="${canonical}"]`).click();await visible(page.getByRole('dialog'));await page.getByRole('dialog').getByRole('button',{name:/Nguồn \(/}).click();await pause(4500);await page.getByRole('dialog').getByRole('button',{name:/Lịch sử \(/}).click();await pause(4500);await page.getByRole('button',{name:'Hoàn tác',exact:true}).click();await page.getByRole('dialog').locator('.drawer-title>.status-badge').filter({hasText:'Đang chờ'}).waitFor({state:'visible',timeout:8000});await pause(3000);await page.getByRole('button',{name:'Đóng chi tiết'}).click();
 mark('Cùng ID: tạo, đổi hạn, gắn nguồn, bị chặn, duyệt hoàn thành và hoàn tác; đây là kiểm tra quy trình bằng kịch bản cố định, không chứng minh chất lượng LLM.');
 await goto('/workflow');await visible(page.getByRole('heading',{name:'Luồng công việc',exact:true}));await visible(page.getByRole('heading',{name:'Phụ thuộc & nguồn của cùng công việc',exact:true}));mark('Sơ đồ thực từ công việc trong dự án: hiển thị nguồn và trạng thái đã lưu. Không bịa quan hệ phụ thuộc; chỉ hiện quan hệ có dữ liệu.');await page.getByRole('heading',{name:'Phụ thuộc & nguồn của cùng công việc',exact:true}).scrollIntoViewIfNeeded();await pause(6000);
 await goto('/integrations');await visible(page.getByRole('heading',{name:'Nơi hội thoại gặp công việc.'}));await pause(6000);mark('Kết nối hiển thị trạng thái thật. Không giả Telegram, Slack hay Trello đã cài; chưa có token bot thật.');await goto('/tasks');await visible(page.getByRole('heading',{name:'Công việc',exact:true}));const tail=Math.max(0,130000-elapsed());if(tail)await pause(tail);
};
try{
 if(localVerified){await localFlow();completed=true;}else{
 await goto('/');await visible(page.getByRole('button',{name:'Mở không gian dùng thử'}));mark('Mở sản phẩm thật trên trình duyệt. Dùng không gian giả lập riêng, không ghi khóa hoặc dữ liệu thật.');await pause(4000);
 await page.getByRole('button',{name:'Mở không gian dùng thử'}).click();await visible(page.getByRole('heading',{name:'Một ngày rõ việc.'}));await pause(5000);
 // Actual workspace policy API, not generated UI or model output. All AI changes remain reviewable.
 const setting=await page.request.patch(`${baseURL}/api/v1/settings`,{data:{automation_policy:'observe'},headers:{Origin:target.origin}});if(!setting.ok())throw new Error('Cannot enable review policy.');
 await goto('/capture');await visible(page.locator('#capture-text'));
 const text='Bảo: An chuẩn bị bản hướng dẫn kiểm thử đăng nhập cho bản demo của nhóm, hạn ngày 30/11/2026 nhé.\nAn: Mình nhận chuẩn bị bản hướng dẫn kiểm thử đăng nhập, gồm các bước và kết quả mong đợi, hoàn thành trước ngày 30/11/2026.';
 await page.locator('#capture-text').fill(text);await page.getByLabel('Người gửi / phát biểu').selectOption({label:'Bảo'});mark('Nội dung hư cấu mới, không thuộc DEMO_FIXTURE. Đồng ý xử lý rồi gọi AI thật để trích xuất cam kết.');await pause(5000);
 await page.locator('.capture-editor>.consent-box input').check();
 const ingestResponse=page.waitForResponse(response=>response.url().includes('/api/v1/ingest/text')&&response.request().method()==='POST',{timeout:remaining()});
 await page.getByRole('button',{name:'Gửi nội dung để xử lý'}).click();const ingest=await ingestResponse;if(ingest.status()!==202)throw new Error('Live capture not accepted.');const queued=await ingest.json();
 // Keep genuine loading latency on screen. UI polling is not a simulated success.
 const jobDeadline=Math.min(Date.now()+80000,started+115000);let job;
 while(Date.now()<jobDeadline){check();const response=await page.request.get(`${baseURL}/api/v1/jobs/${queued.job_id}`);if(!response.ok())throw new Error('Cannot read live capture job.');job=await response.json();if(['succeeded','failed'].includes(job.state))break;await pause(1000);}
 if(job?.state!=='succeeded'||job.result?.model_status!=='LIVE_AI')throw new Error('Live capture did not produce LIVE_AI within recording budget.');
 mark('Kết quả LIVE_AI đã trả về qua API thật. Kiểm tra đề xuất và bằng chứng trước khi duyệt.');await goto('/inbox');
 const pending=page.locator('.proposal-card').filter({has:page.getByRole('button',{name:'Duyệt thay đổi'})}).first();await visible(pending);await pending.scrollIntoViewIfNeeded();await pause(5000);await pending.getByRole('button',{name:'Duyệt thay đổi'}).click();await visible(page.getByRole('dialog'));await page.getByRole('dialog').getByRole('button',{name:/Nguồn \(/}).click();await pause(5000);await page.getByRole('button',{name:'Đóng chi tiết'}).click();
 await goto('/assistant');await visible(page.getByLabel('Câu hỏi của bạn',{exact:true}));if(remaining()<30000)throw new Error('Insufficient remaining budget for one honest assistant request.');
 await page.getByLabel('Câu hỏi của bạn',{exact:true}).fill('Ai phụ trách bản hướng dẫn kiểm thử đăng nhập, hạn ngày nào và còn điều gì chưa rõ? Trả lời ngắn, dẫn nguồn công việc.');await page.getByRole('checkbox').check();mark('Hỏi trợ lý thật trong phạm vi không gian. Câu trả lời chỉ hỗ trợ đối chiếu, không tự hoàn thành hay gửi báo cáo.');
 const assistantResponse=page.waitForResponse(response=>response.url().endsWith('/api/v1/assistant/ask'),{timeout:remaining()});await page.getByRole('button',{name:'Hỏi trợ lý'}).click();const assistant=await assistantResponse;if(!assistant.ok())throw new Error('Live assistant request failed.');const answer=await assistant.json();if(answer.model_status!=='LIVE_AI')throw new Error('Assistant did not return LIVE_AI.');await visible(page.locator('.assistant-answer'));await page.locator('.assistant-answer').scrollIntoViewIfNeeded();await pause(6000);
 if(await page.locator('.assistant-citation').count()){await page.locator('.assistant-citation').first().click();await visible(page.getByRole('dialog'));await pause(4000);await page.getByRole('button',{name:'Đóng chi tiết'}).click();}
 await goto('/integrations');await visible(page.getByRole('heading',{name:'Nơi hội thoại gặp công việc.'}));mark('Trạng thái kết nối thật: không giả Slack, Trello hoặc Telegram đã được cài. ASR chưa xác minh không được gọi là phiên âm thành công.');await pause(5000);
 await goto('/tasks');await visible(page.getByRole('heading',{name:'Công việc',exact:true}));mark('Bảng công việc thật: một công việc chính, bằng chứng và lịch sử. Không thực hiện hành động bên ngoài.');
 const tail=Math.max(0,130000-elapsed());if(tail)await pause(tail);completed=true;
}
}catch(error){safeFailure=error instanceof Error?error.message:'Recording failed.';mark('Bản ghi dừng vì kiểm tra thực tế chưa đạt; không được công bố là demo hoàn chỉnh.');}
finally{clearTimeout(watchdog);await context.close().catch(()=>{});await browser.close().catch(()=>{});}
const raw=await video.path();await copyFile(raw,path.join(run,'actual.webm'));
const convert=spawnSync('ffmpeg',['-hide_banner','-loglevel','error','-n','-i',path.join(run,'actual.webm'),'-an','-c:v','libx264','-preset','veryfast','-crf','22','-pix_fmt','yuv420p','-movflags','+faststart',path.join(run,'actual.mp4')],{encoding:'utf8',timeout:120000});
if(convert.status!==0)throw new Error('Actual browser video saved; MP4 conversion failed.');
const probe=spawnSync('ffprobe',['-v','error','-show_entries','format=duration','-of','json',path.join(run,'actual.mp4')],{encoding:'utf8'});if(probe.status!==0)throw new Error('Cannot verify MP4 duration.');
const duration=Number(JSON.parse(probe.stdout).format.duration);
const summary={completed:completed&&duration<=180,duration_seconds:duration,actual_browser_recording:true,mode:localVerified?'LOCAL_CPU_ASR_AND_DEMO_FIXTURE':'LIVE_AI',speed:1,application_requests:requests,limitations:localVerified?['CPU ASR is an actual request on public JFK sample audio; no live microphone claim.','Task extraction is controlled DEMO_FIXTURE, not a live LLM result.','Canonical workflow uses actual product/API/worker and no generated output frames.','No verified live Telegram/Slack/Trello install or public deployment.','Video has no audio track, overlays or speed changes.']:['Only fictional demo workspace content.','Capture and assistant are actual API/model calls; no mocks or inserted frames.','API adapters may have bounded internal provider retries; application request count is not provider HTTP request count.','No live messenger install, ASR, audio track or public deployment verification from this recording.'],failure:safeFailure,chapters:marks};
await writeFile(path.join(run,'recording.json'),JSON.stringify(summary,null,2)+'\n');
console.log(JSON.stringify({directory:run,completed:summary.completed,duration_seconds:duration,application_requests:requests,failure:safeFailure}));
if(!summary.completed)process.exitCode=1;

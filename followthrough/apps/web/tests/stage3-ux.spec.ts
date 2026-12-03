import { expect, test, type Page } from '@playwright/test';

const PNG_1X1_B64 =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYAAAAAEAAfYXOFUAAAAASUVORK5CYII=';

const noOverflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

const session = {
  workspace: { id: 'w-s3', name: 'Đội Chung Kết', timezone: 'Asia/Ho_Chi_Minh', automation_policy: 'balanced' },
  project: { id: 'p-s3', name: 'Sprint & Xử lý sự cố' },
  person: { id: 'u-admin', display_name: 'Bảo', role: 'admin' },
  synthetic: false,
  kind: 'public_trial',
};

const people = [
  { id: 'u-admin', display_name: 'Bảo', aliases: [], role: 'admin' },
  { id: 'u-an', display_name: 'Đặng An', aliases: ['An'], role: 'member' },
  { id: 'u-tuan', display_name: 'Tuấn', aliases: [], role: 'member' },
];

const tasks = [
  {
    id: 'task-1',
    workspace_id: 'w-s3',
    project_id: 'p-s3',
    title: 'Xử lý lỗi timeout cổng VietQR',
    description: '',
    owner_id: 'u-an',
    owner_name: 'Đặng An',
    status: 'open',
    due_date: '2026-12-05',
    due_precision: 'date',
    version: 3,
    sync_state: 'synced',
    created_at: '2026-12-01T02:00:00Z',
    updated_at: '2026-12-02T03:00:00Z',
    manual_locks: [],
    deadline_changes: 2,
    evidence_count: 2,
    blocking_task_ids: [],
    drift_risk: 'high',
    drift_reasons: ['Dời hạn 2 lần'],
  },
];

const ambiguousProposal = {
  id: 'prop-clarify-1',
  operation: 'CREATE',
  project_id: 'p-s3',
  target_id: null,
  expected_version: null,
  patch: { title: 'Chốt banner tuyển dụng' },
  evidence: [
    {
      id: 'ev-1',
      source_event_id: 'src-1',
      quote: 'Anh An chốt banner tuyển dụng cuối tuần giúp mình nhé',
      char_start: 0,
      char_end: 50,
      provider: 'slack',
      occurred_at: '2026-12-02T03:00:00Z',
      source_url: null,
      unavailable: false,
    },
  ],
  reason_codes: ['EXACT_SOURCE_GROUNDING', 'MODEL_PROPOSAL'],
  status: 'pending',
  title: 'Chốt banner tuyển dụng',
  uncertainties: ['Cần làm rõ thời hạn: cuối tuần'],
  clarification_options: {
    due_date_options: [
      { label: 'Thứ Bảy (05/12)', due_date: '2026-12-05' },
      { label: 'Chủ Nhật (06/12)', due_date: '2026-12-06' },
    ],
    owner_candidates: [
      { id: 'u-an', display_name: 'Đặng An' },
      { id: 'u-tuan', display_name: 'Tuấn' },
    ],
  },
  created_at: '2026-12-02T03:00:00Z',
};

const coordinationPayload = {
  needs_owner: [],
  needs_due: [],
  overdue: [],
  blocked: [],
  drifting: [
    {
      id: 'task-1',
      title: 'Xử lý lỗi timeout cổng VietQR',
      owner_id: 'u-an',
      owner_name: 'Đặng An',
      due_date: '2026-12-05',
      status: 'open',
      version: 3,
      deadline_changes: 2,
      waiting_on_task_ids: [],
      evidence_ids: ['ev-1'],
    },
  ],
  review_queue: [],
  workload: [],
  followup_drafts: [
    {
      task_id: 'task-1',
      owner_id: 'u-an',
      owner_name: 'Đặng An',
      due_date: '2026-12-05',
      reasons: ['DEADLINE_DRIFT'],
      evidence_ids: ['ev-1'],
      draft: 'BẢN NHÁP — Đặng An vui lòng xác nhận tình trạng việc “Xử lý lỗi timeout cổng VietQR”. Chưa gửi thông báo.',
      sent: false,
    },
  ],
  as_of_date: '2026-12-02',
  notice: 'Mọi nhắc việc là bản nháp chưa gửi.',
};

const analyticsPayload = {
  total_tasks: 4,
  by_status: { open: 2, in_progress: 1, blocked: 0, done: 1, cancelled: 0 },
  completion_rate: 0.25,
  evidence_grounded_tasks: 4,
  evidence_coverage_rate: 1.0,
  duplicates_avoided: 5,
  drifting_tasks: 1,
  proposals: { pending: 1, accepted: 3, rejected: 0, approval_rate: 1.0 },
  sources_total: 6,
  sources_by_provider: { slack: 4, manual: 2 },
  jobs_succeeded: 6,
  jobs_failed: 0,
  weekly_activity: [
    { week_start: '2026-11-09', created: 1, completed: 0, updates_merged: 0 },
    { week_start: '2026-11-16', created: 2, completed: 1, updates_merged: 1 },
    { week_start: '2026-11-23', created: 1, completed: 0, updates_merged: 2 },
    { week_start: '2026-11-30', created: 2, completed: 1, updates_merged: 3 },
  ],
  notice: 'Số liệu đo trực tiếp từ cơ sở dữ liệu.',
};

test('SIMULATED command center shows Coordination, Analytics, grouped nav and clean mobile layout', async ({ page }) => {
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/v1/events/stream') {
      return route.fulfill({
        status: 200,
        contentType: 'text/event-stream; charset=utf-8',
        body: 'event: connected\ndata: {"workspace_id":"w-s3","tasks_count":1,"pending_proposals":1}\n\n',
      });
    }
    const map: Record<string, unknown> = {
      '/api/ready': { database: true, llm_configured: true, model_status: 'LIVE_CONFIGURED', worker: 'SIMULATED' },
      '/api/v1/session': session,
      '/api/v1/tasks': { items: tasks },
      '/api/v1/people': { items: people },
      '/api/v1/projects': { items: [session.project] },
      '/api/v1/proposals': { items: [ambiguousProposal] },
      '/api/v1/integrations': { items: [] },
      '/api/v1/decisions': { items: [] },
      '/api/v1/sources': { items: [] },
      '/api/v1/briefs/today': { due_today: [], overdue: [], waiting: [], needs_review: 1, summary: 'Có 1 việc cần kiểm tra trôi hạn.' },
      '/api/v1/projects/p-s3/coordination': coordinationPayload,
      '/api/v1/analytics': analyticsPayload,
    };
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(map[path] ?? { items: [] }) });
  });

  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Điều phối rủi ro và nhắc việc' })).toBeVisible();
  await expect(page.getByText('BẢN NHÁP · CHƯA GỬI')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Phân tích thực thi từ dữ liệu thật' })).toBeVisible();
  await expect(page.getByText('Bản sao đã tránh được')).toBeVisible();
  await expect(page.getByText('Nhịp 4 tuần gần nhất')).toBeVisible();
  expect(await noOverflow(page)).toBe(true);
});

test('SIMULATED Inbox 1-click clarification sends selected date patch on accept', async ({ page }) => {
  const acceptedBodies: unknown[] = [];
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === `/api/v1/proposals/${ambiguousProposal.id}/accept` && route.request().method() === 'POST') {
      acceptedBodies.push(route.request().postDataJSON());
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ task: tasks[0] }) });
    }
    const map: Record<string, unknown> = {
      '/api/ready': { database: true, llm_configured: true, model_status: 'LIVE_CONFIGURED', worker: 'SIMULATED' },
      '/api/v1/session': session,
      '/api/v1/tasks': { items: tasks },
      '/api/v1/people': { items: people },
      '/api/v1/projects': { items: [session.project] },
      '/api/v1/proposals': { items: [ambiguousProposal] },
      '/api/v1/integrations': { items: [] },
      '/api/v1/decisions': { items: [] },
      '/api/v1/sources': { items: [] },
      '/api/v1/briefs/today': { due_today: [], overdue: [], waiting: [], needs_review: 1, summary: '' },
    };
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(map[path] ?? { items: [] }) });
  });

  await page.goto('/inbox');
  await expect(page.getByText('Chọn nhanh thời hạn:')).toBeVisible();
  await page.getByRole('button', { name: 'Thứ Bảy (05/12)' }).click();
  expect(acceptedBodies).toEqual([{ patch: { title: 'Chốt banner tuyển dụng', due_date: '2026-12-05' } }]);
  expect(await noOverflow(page)).toBe(true);
});

test('SIMULATED Capture Zalo screenshot OCR populates editable textarea and CreateWorkspace sends selected template', async ({ page }) => {
  const createdWorkspaces: unknown[] = [];
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/v1/capture/ocr' && route.request().method() === 'POST') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          text: 'Bảo: An hoàn thiện slide trước 17h thứ 6 nhé.',
          model_status: 'LIVE_VISION_OCR',
          ingested: false,
          mime: 'image/png',
          bytes: 67,
        }),
      });
    }
    if (path === '/api/v1/workspaces/public' && route.request().method() === 'POST') {
      createdWorkspaces.push(route.request().postDataJSON());
      return route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ error: { code: 'TEST_STOP', message: 'Dừng kiểm thử' } }) });
    }
    const map: Record<string, unknown> = {
      '/api/ready': { database: true, llm_configured: true, model_status: 'LIVE_CONFIGURED', worker: 'SIMULATED' },
      '/api/v1/session': session,
      '/api/v1/tasks': { items: tasks },
      '/api/v1/people': { items: people },
      '/api/v1/projects': { items: [session.project] },
      '/api/v1/proposals': { items: [] },
      '/api/v1/integrations': { items: [] },
      '/api/v1/decisions': { items: [] },
      '/api/v1/sources': { items: [] },
      '/api/v1/briefs/today': { due_today: [], overdue: [], waiting: [], needs_review: 0, summary: '' },
    };
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(map[path] ?? { items: [] }) });
  });

  await page.goto('/capture');
  const ocrSection = page.getByRole('region', { name: 'Đọc ảnh chụp màn hình chat' });
  await expect(ocrSection).toBeVisible();
  await ocrSection.getByLabel('Tệp ảnh chụp chat').setInputFiles({
    name: 'zalo-chat.png',
    mimeType: 'image/png',
    buffer: Buffer.from(PNG_1X1_B64, 'base64'),
  });
  await ocrSection.getByRole('checkbox').check();
  await ocrSection.getByRole('button', { name: 'Trích xuất văn bản (OCR)' }).click();
  await expect(page.locator('#capture-text')).toHaveValue('Bảo: An hoàn thiện slide trước 17h thứ 6 nhé.');
  expect(await noOverflow(page)).toBe(true);

  // Switch to unauthenticated Welcome to verify 3 template cards
  await page.route('**/api/v1/session', route =>
    route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ error: { code: 'SESSION_REQUIRED', message: 'Chưa vào phiên' } }) }),
  );
  await page.goto('/');
  await page.getByRole('button', { name: /Đội Sản phẩm \/ Kỹ thuật/ }).click();
  const form = page.getByRole('form', { name: 'Tạo workspace cho nhóm' });
  await form.getByLabel('Tên workspace').fill('Team Chung Kết');
  await form.getByLabel('Tên của bạn').fill('Bảo');
  await form.getByRole('button', { name: 'Tạo workspace cho nhóm' }).click();
  expect(createdWorkspaces).toEqual([{ workspace_name: 'Team Chung Kết', display_name: 'Bảo', template: 'sprint_tech' }]);
});

test('SIMULATED rich TaskCard and CoordinationPanel cards support inline quick preview and drawer fallback', async ({ page }) => {
  const richTask = {
    ...tasks[0],
    description: 'Kiểm tra log kết nối sandbox VietQR và tăng timeout retry ở gateway.',
  };
  let currentTask = { ...richTask };
  const patchBodies: unknown[] = [];

  const detailPayload = (taskObj: typeof richTask) => ({
    ...taskObj,
    evidence: [
      {
        id: 'ev-t1',
        source_event_id: 'src-t1',
        quote: 'An kiểm tra giúp lỗi timeout cổng VietQR trước thứ 6 nhé.',
        char_start: 0,
        char_end: 58,
        provider: 'slack',
        occurred_at: '2026-12-02T03:00:00Z',
        source_url: null,
        unavailable: false,
      },
    ],
    history: [
      {
        id: 'hist-1',
        operation: 'PATCH',
        prior_version: 2,
        new_version: taskObj.version,
        patch: { status: taskObj.status },
        before: {},
        actor: 'Bảo',
        created_at: '2026-12-02T04:00:00Z',
        evidence_ids: ['ev-t1'],
      },
    ],
    dependencies: [],
    external_links: [],
  });

  await page.route('**/api/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === '/api/v1/events/stream') {
      return route.fulfill({
        status: 200,
        contentType: 'text/event-stream; charset=utf-8',
        body: 'event: connected\ndata: {"workspace_id":"w-s3","tasks_count":1,"pending_proposals":1}\n\n',
      });
    }
    if (path === '/api/v1/tasks/task-1' && req.method() === 'PATCH') {
      const body = req.postDataJSON();
      patchBodies.push(body);
      currentTask = {
        ...currentTask,
        ...body.patch,
        version: currentTask.version + 1,
      };
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(currentTask) });
    }
    if (path === '/api/v1/tasks/task-1' && req.method() === 'GET') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(detailPayload(currentTask)) });
    }
    const map: Record<string, unknown> = {
      '/api/ready': { database: true, llm_configured: true, model_status: 'LIVE_CONFIGURED', worker: 'SIMULATED' },
      '/api/v1/session': session,
      '/api/v1/tasks': { items: [currentTask] },
      '/api/v1/people': { items: people },
      '/api/v1/projects': { items: [session.project] },
      '/api/v1/proposals': { items: [ambiguousProposal] },
      '/api/v1/integrations': { items: [] },
      '/api/v1/decisions': { items: [] },
      '/api/v1/sources': { items: [] },
      '/api/v1/briefs/today': { due_today: [], overdue: [], waiting: [], needs_review: 1, summary: '' },
      '/api/v1/projects/p-s3/coordination': coordinationPayload,
      '/api/v1/analytics': analyticsPayload,
    };
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(map[path] ?? { items: [] }) });
  });

  await page.goto('/');

  const focusCard = page.locator('.focus-task-list [data-task-id="task-1"]');
  const riskCard = page.locator('.coordination-panel .draft-card').first();

  await expect(focusCard).toContainText(richTask.title);
  await expect(focusCard).toContainText(richTask.description);
  await expect(focusCard).toContainText(session.project.name);

  await expect(riskCard).toContainText(richTask.title);
  await expect(riskCard).toContainText(richTask.description);

  // Expand inline preview on focus TaskCard without opening TaskDetail dialog
  await focusCard.getByRole('button', { name: 'Xem nhanh' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(focusCard).toContainText('An kiểm tra giúp lỗi timeout cổng VietQR trước thứ 6 nhé.');
  expect(await noOverflow(page)).toBe(true);

  // 1-click quick status transition sends PATCH with expected_version and patch.status
  await focusCard.getByRole('button', { name: 'Đang làm', exact: true }).click();
  await expect.poll(() => patchBodies.length).toBe(1);
  expect(patchBodies[0]).toEqual({ expected_version: 3, patch: { status: 'in_progress' } });

  // Expand inline preview on CoordinationPanel draft card without opening TaskDetail dialog
  await riskCard.getByRole('button', { name: 'Xem nhanh' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(riskCard).toContainText('An kiểm tra giúp lỗi timeout cổng VietQR trước thứ 6 nhé.');
  expect(await noOverflow(page)).toBe(true);

  // Clicking card title / Mở việc still opens full TaskDetail dialog
  await riskCard.getByRole('button', { name: 'Mở việc' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByTestId('canonical-id')).toHaveText('task-1');
});

'use client';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useState } from 'react';
import { useHub } from './workspace';
import { isDemoSession } from '@/lib/api';
import { Icon } from './icons';
import { SessionImport } from './session-import';
import { CreateWorkspace } from './create-workspace';
import { InvitePanel, PersonalCodeDialog } from './invite-panel';

export const navigation = [
  ['/', 'Hôm nay', 'today'],
  ['/inbox', 'Inbox AI', 'inbox'],
  ['/tasks', 'Công việc', 'tasks'],
  ['/workflow', 'Luồng công việc', 'workflow'],
  ['/assistant', 'Trợ lý', 'assistant'],
  ['/projects', 'Dự án', 'projects'],
  ['/meetings', 'Cuộc họp', 'meetings'],
  ['/decisions', 'Quyết định', 'decisions'],
  ['/nhan-su', 'Nhân sự (HR)', 'people'],
  ['/integrations', 'Kết nối', 'integrations'],
  ['/settings', 'Cài đặt', 'settings'],
];

// Public product page: rendered without the workspace chrome and without a session.
export const bareRoutes = ['/gioi-thieu'];
// Inside the workspace chrome but usable without a session (falls back to sample data).
export const openRoutes = ['/nhan-su'];

export function Shell({ children }: { children: React.ReactNode }) {
  const hub = useHub();
  const pathname = usePathname();
  const router = useRouter();
  const [menu, setMenu] = useState(false);
  const [resetPrompt, setResetPrompt] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const demo = isDemoSession(hub.session);
  const open = openRoutes.includes(pathname);

  const handleNav = async (event: React.MouseEvent<HTMLAnchorElement>, href: string) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    setMenu(false);
    if (hub.session || openRoutes.includes(href)) return;
    event.preventDefault();
    if (!hub.loading && (await hub.start())) router.push(href);
  };

  const copyColleagueInvite = async () => {
    if (!hub.session) return;
    const tok = await hub.issueColleagueToken(hub.session.person.id);
    if (!tok) return;
    try {
      if (!navigator.clipboard?.writeText) throw new Error('CLIPBOARD_UNAVAILABLE');
      await navigator.clipboard.writeText(tok);
      hub.notify(
        `Đã sao chép mã phiên của ${hub.session.person.display_name}. Mở tab ẩn danh và dán vào “Mở không gian riêng” để 2 người phối hợp cùng lúc.`,
      );
    } catch {
      hub.notify(
        'Không sao chép được mã phiên. Trình duyệt chưa cấp quyền clipboard; không chia sẻ khóa quản trị để thay thế.',
      );
    }
  };

  const navGroups: [string, string[][]][] = [
    ['Hàng ngày', navigation.slice(0, 4)],
    ['Tri thức & Nhóm', navigation.slice(4, 9)],
    ['Hệ thống', navigation.slice(9)],
  ];

  if (bareRoutes.includes(pathname) || pathname === '/join' || pathname.startsWith('/join/')) {
    return <>{children}</>;
  }

  const pendingCount = hub.proposals.filter(item => item.status === 'pending').length;

  return (
    <>
      <a href="#main" className="skip-link">
        Đến nội dung chính
      </a>
      <div className="app-shell">
        <aside className={`sidebar ${menu ? 'visible' : ''}`}>
          <Link href="/" className="wordmark">
            <span className="brand-mark" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            followthrough<span className="brand-dot">.</span>
          </Link>

          <div className="workspace-label">
            <span className="workspace-avatar">
              {hub.session?.workspace.name?.slice(0, 1).toUpperCase() || 'F'}
            </span>
            <div>
              <strong>{hub.session?.workspace.name || 'Không gian của bạn'}</strong>
              <small>
                {hub.session
                  ? demo
                    ? 'Dùng thử · Giả lập'
                    : hub.session.kind === 'public_trial'
                      ? 'Workspace nhóm'
                      : hub.session.kind === 'showcase'
                        ? 'Showcase · Slack & Trello'
                        : 'Không gian riêng'
                  : 'Chưa mở phiên'}
              </small>
            </div>
          </div>

          <nav aria-label="Điều hướng chính">
            {navGroups.map(([groupLabel, items]) => (
              <div key={groupLabel} className="nav-group">
                <div className="nav-caption">{groupLabel}</div>
                {items.map(([href, label, icon]) => (
                  <Link
                    key={href}
                    href={href}
                    onClick={event => {
                      void handleNav(event, href);
                    }}
                    aria-disabled={!hub.session && hub.loading}
                    title={!hub.session ? `Mở không gian dùng thử riêng để dùng ${label}` : undefined}
                    className={pathname === href ? 'active' : ''}
                    aria-current={pathname === href ? 'page' : undefined}
                  >
                    <Icon name={icon} size={17} />
                    <span>{label}</span>
                    {href === '/inbox' && pendingCount > 0 && (
                      <b className="nav-count">{pendingCount}</b>
                    )}
                  </Link>
                ))}
              </div>
            ))}
          </nav>

          <div className="sidebar-bottom">
            {hub.session && (
              <div className="session-buttons">
                {demo && (
                  <button type="button" onClick={() => setResetPrompt(true)}>
                    Đặt lại dữ liệu mẫu
                  </button>
                )}
                <button type="button" onClick={() => hub.logout()} aria-label="Đăng xuất">
                  <Icon name="logout" size={16} />
                </button>
              </div>
            )}
            <div className="sidebar-version">
              {hub.session && !demo
                ? hub.session.kind === 'public_trial'
                  ? 'Bản thử nghiệm · Dữ liệu nhóm'
                  : hub.session.kind === 'showcase'
                    ? 'Showcase · Kết nối trực tiếp'
                    : 'Không gian riêng · Đã xác thực'
                : 'Bản thử nghiệm · Sổ cái cam kết'}
            </div>
          </div>
        </aside>

        {menu && (
          <button
            type="button"
            className="sidebar-overlay"
            onClick={() => setMenu(false)}
            aria-label="Đóng điều hướng"
          />
        )}

        <div className="main-shell">
          <header className="topbar">
            <button
              type="button"
              className="mobile-menu icon-button"
              onClick={() => setMenu(!menu)}
              aria-label="Mở điều hướng"
            >
              <Icon name="menu" />
            </button>
            <div className="breadcrumb">
              <span>Không gian làm việc</span>
              <span>/</span>
              <strong>
                {navigation.find(([href]) => href === pathname)?.[1] ||
                  (pathname === '/capture' ? 'Ghi nhận nhanh' : 'Chi tiết')}
              </strong>
            </div>

            <div className="topbar-right">
              {hub.session && hub.liveStream === 'connected' && (
                <span className="live-pill" title="Đang nhận cập nhật trực tiếp qua SSE">
                  <span />
                  Trực tiếp
                </span>
              )}
              <span className={`model-pill ${hub.ready?.llm_configured ? 'configured' : ''}`}>
                <span />
                {hub.ready?.llm_configured ? 'AI đã cấu hình' : 'AI trực tiếp chưa khả dụng'}
              </span>
              {hub.session && hub.people.length > 0 && demo && (
                <div className="persona-switcher">
                  <select
                    aria-label="Đổi góc nhìn thành viên"
                    className="persona-select"
                    value={hub.session.person.id}
                    onChange={event => {
                      void hub.switchPerson(event.target.value);
                    }}
                  >
                    {hub.people.map(person => (
                      <option key={person.id} value={person.id}>
                        {person.display_name}
                        {person.role === 'admin' ? ' (Quản lý)' : ''}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="button secondary small"
                    onClick={() => {
                      void copyColleagueInvite();
                    }}
                    title="Tạo mã phiên riêng cho đồng nghiệp ở tab khác"
                  >
                    Mã đồng nghiệp
                  </button>
                </div>
              )}
              {hub.session && !demo && (
                <button
                  type="button"
                  className="button secondary small"
                  onClick={() => setInviteOpen(true)}
                  title="Mời người khác và xem mã cá nhân"
                >
                  Mã mời
                </button>
              )}
              <Link
                href="/capture"
                onClick={event => {
                  void handleNav(event, '/capture');
                }}
                aria-disabled={!hub.session && hub.loading}
                className="button primary small"
              >
                <Icon name="plus" size={15} />
                <span>Ghi nhận nhanh</span>
              </Link>
              <span
                className="profile-avatar"
                title={
                  hub.session
                    ? `Đang xem với vai trò ${hub.session.person.display_name}`
                    : 'Bạn trong không gian giả lập'
                }
              >
                {hub.session?.person.display_name?.slice(0, 1) || 'B'}
              </span>
            </div>
          </header>

          <main id="main">
            {hub.error && (
              <div className="global-error" role="alert">
                <span>{hub.error}</span>
                <button type="button" onClick={() => hub.refresh().catch(() => {})}>
                  Thử kết nối lại
                </button>
              </div>
            )}
            {open ? (
              children
            ) : hub.loading && !hub.session ? (
              <div className="initial-loading">
                <span className="spinner" />
                Đang mở không gian…
              </div>
            ) : !hub.session ? (
              <Welcome />
            ) : (
              children
            )}
          </main>

          <footer className="app-footer">
            <span>FOLLOWTHROUGH · Sổ cái cam kết từ hội thoại đến thực thi.</span>
            <span>Không liên kết chính thức với MoMo. Không thực hiện giao dịch.</span>
          </footer>
        </div>
      </div>

      {inviteOpen && <InvitePanel onClose={() => setInviteOpen(false)} />}
      <PersonalCodeDialog />

      {hub.toast && (
        <div className="toast" role="status">
          <Icon name="check" size={17} />
          <span>{hub.toast}</span>
          <button type="button" onClick={() => hub.notify('')} aria-label="Đóng thông báo">
            <Icon name="close" size={15} />
          </button>
        </div>
      )}

      {resetPrompt && (
        <div className="modal-backdrop">
          <div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="reset-title"
            className="confirm-dialog"
          >
            <h2 id="reset-title">Đặt lại không gian giả lập?</h2>
            <p>
              Các thay đổi trong không gian dùng thử này sẽ được thay bằng dữ liệu mẫu. Không ảnh
              hưởng phiên của người khác.
            </p>
            <div className="dialog-actions">
              <button type="button" className="button secondary" onClick={() => setResetPrompt(false)}>
                Giữ nguyên
              </button>
              <button
                type="button"
                className="button primary"
                onClick={async () => {
                  await hub.reset();
                  setResetPrompt(false);
                }}
              >
                Đặt lại dữ liệu mẫu
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function Welcome() {
  const hub = useHub();
  const pathname = usePathname();
  const routeName = navigation.find(([href]) => href === pathname)?.[1];
  const gated = pathname !== '/' && !!routeName;

  return (
    <section className="welcome">
      <div className="welcome-copy">
        <span className="tag neutral">Từ hội thoại đến thực thi</span>
        <h1>
          {gated ? (
            <>
              Mở không gian để dùng
              <br />
              <em>{routeName}.</em>
            </>
          ) : (
            <>
              Điều đã thống nhất.
              <br />
              <em>Đừng để trôi đi.</em>
            </>
          )}
        </h1>
        <p>
          {gated
            ? `Bạn đang mở ${routeName}. Nội dung thuộc không gian đã xác thực. Mở phiên dùng thử riêng hoặc đăng nhập không gian riêng bên dưới; sau đó bạn vẫn ở đúng mục này.`
            : 'Một công việc, nhiều nguồn cập nhật. Theo dõi cam kết, đối chiếu trích dẫn nguyên văn và duyệt thay đổi trước khi ghi sổ cái.'}
        </p>

        <CreateWorkspace />

        <button
          type="button"
          disabled={hub.loading}
          className="button secondary"
          onClick={() => hub.start()}
        >
          Mở không gian dùng thử <Icon name="arrow" size={16} />
        </button>

        <small>
          Dữ liệu mẫu · Không cần tài khoản · Tạo phiên riêng ·{' '}
          <Link href="/gioi-thieu">Tìm hiểu sản phẩm</Link>
        </small>

        <SessionImport />
      </div>

      <aside className="welcome-proof" aria-label="Ví dụ đối chiếu một công việc qua nhiều nguồn">
        <div className="welcome-proof-head">
          <strong>Bản ghi cam kết chuẩn</strong>
          <code>Minh họa cố định</code>
        </div>
        <div className="welcome-proof-body">
          <div className="welcome-proof-quote">
            “An hoàn thiện tài liệu API trước 28/11 nhé.” — Biên bản họp [4..52]
          </div>
          <div className="welcome-proof-task">
            <span className="status-badge in_progress">Đang làm</span>
            <h3>Hoàn thiện tài liệu API thanh toán</h3>
            <div className="welcome-proof-meta">
              <span className="avatar indigo">A</span>
              <span>An</span>
              <span className="mono">· 28/11 → 29/11</span>
            </div>
          </div>
          <div className="welcome-proof-foot">
            <span>Cùng 1 mã định danh · Không tạo bản sao</span>
            <span>Có lịch sử · Hoàn tác được</span>
          </div>
        </div>
      </aside>

      <div className="welcome-disclosure">
        <Icon name="source" size={18} />
        <p>
          <strong>Minh bạch trạng thái thật.</strong> Chưa có khóa AI: công việc thủ công vẫn dùng
          được; kịch bản cố định được gắn nhãn <code>DEMO_FIXTURE</code>. Slack, Trello và phiên âm
          không được giả làm đã kết nối.
        </p>
      </div>
    </section>
  );
}

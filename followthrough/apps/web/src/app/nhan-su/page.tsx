'use client';
import { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { dateOnly, operationLabel, todayDate } from '@/lib/api';
import { sampleSource } from '@/lib/hr/sample-data';
import { workspaceSource } from '@/lib/hr/workspace-source';
import { channelText, statusText, type HrActivity, type HrDataset, type HrSource, type HrStatus, type HrTask } from '@/lib/hr/types';

const sources: HrSource[] = [sampleSource, workspaceSource];
const laneColors = ['#1548D8', '#156A43', '#B45309', '#B42318', '#0F766E', '#475569', '#0369A1', '#7C2D12'];
const UNKNOWN = '__unknown__';
const MAX_LANES = 8;
const PAGE = 25;
const jump = (id: string) => { if (typeof document !== 'undefined') document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); };

const tz = 'Asia/Ho_Chi_Minh';
const dayKey = (value: string) => new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(value));
const timeOf = (value: string) => new Intl.DateTimeFormat('vi-VN', { timeZone: tz, hour: '2-digit', minute: '2-digit' }).format(new Date(value));
function dayLabel(key: string) {
  const today = todayDate(); const yesterday = dayKey(new Date(Date.now() - 86400000).toISOString());
  const label = new Intl.DateTimeFormat('vi-VN', { timeZone: tz, weekday: 'long', day: '2-digit', month: '2-digit' }).format(new Date(`${key}T12:00:00+07:00`));
  return key === today ? `Hôm nay · ${label}` : key === yesterday ? `Hôm qua · ${label}` : label.charAt(0).toUpperCase() + label.slice(1);
}
const initial = (name: string) => (name.trim().split(/\s+/).pop() || '?').charAt(0).toUpperCase();
const kindText: Record<HrActivity['kind'], string> = { created: 'Tạo việc', assigned: 'Giao việc', due_changed: 'Đổi hạn', started: 'Bắt đầu', waiting: 'Đang chờ', completed: 'Hoàn thành', reopened: 'Mở lại', cancelled: 'Hủy', edited: 'Cập nhật', evidence: 'Bổ sung', dependency: 'Phụ thuộc', undone: 'Hoàn tác' };

export default function HrDashboard() {
  const hub = useHub();
  const pendingProposals = hub.proposals.filter(proposal => proposal.status === 'pending');
  const [sourceId, setSourceId] = useState('sample');
  const [rawData, setData] = useState<HrDataset | null>(null); const [loadedScope, setLoadedScope] = useState(''); const requestVersion = useRef(0);
  const [error, setError] = useState('');
  const [person, setPerson] = useState('all');
  const [tab, setTab] = useState<'all' | HrStatus>('all');
  const [shown, setShown] = useState(PAGE);
  const source = sources.find(item => item.id === sourceId) || sampleSource;
  const canUseWorkspace = !!hub.session;
  // Signed-in users see their own workspace first; sample stays selectable and labelled.
  const chose = useRef(false);
  useEffect(() => { if (hub.session && !chose.current) setSourceId('workspace'); }, [hub.session]);

  const scope = `${source.id}:${hub.session?.workspace.id || 'public'}:${hub.session?.person.id || 'anonymous'}:${hub.generation}`;
  useEffect(() => {
    const current = ++requestVersion.current;
    if (source.id === 'workspace' && !canUseWorkspace) { setData(null); setSourceId('sample'); return; }
    const controller = new AbortController(); setError(''); setData(null); setPerson('all'); setShown(PAGE);
    source.load(controller.signal).then(result => { if (!controller.signal.aborted && current === requestVersion.current) { setData(result); setLoadedScope(scope); } }).catch(err => { if (!controller.signal.aborted && current === requestVersion.current) setError((err as Error).message || 'Chưa tải được dữ liệu.'); });
    return () => { requestVersion.current++; controller.abort(); };
  }, [source, canUseWorkspace, hub.generation, hub.session?.workspace.id, hub.session?.person.id, scope]);
  const data = loadedScope === scope ? rawData : null;

  const view = useMemo(() => {
    if (!data) return null;
    const names = new Map(data.people.map(item => [item.id, item.name]));
    const counts = { todo: 0, doing: 0, done: 0, cancelled: 0, waiting: 0 };
    for (const task of data.tasks) { counts[task.status]++; if (task.status === 'doing' && task.waiting) counts.waiting++; }
    const active = data.tasks.length - counts.cancelled;
    const progress = active ? Math.round(counts.done / active * 100) : 0;
    const lanesIds = data.people.map(item => item.id);
    if (data.activities.some(item => !item.personId || !names.has(item.personId))) lanesIds.push(UNKNOWN);
    const lanes = lanesIds.slice(0, MAX_LANES);
    const color = (id: string | null) => { const index = lanesIds.indexOf(id && names.has(id) ? id : UNKNOWN); return laneColors[(index < 0 ? lanesIds.length : index) % laneColors.length]; };
    const lastBy = new Map<string, HrActivity>();
    for (const item of data.activities) if (item.personId && (!lastBy.has(item.personId) || lastBy.get(item.personId)!.at < item.at)) lastBy.set(item.personId, item);
    const taskTitle = new Map(data.tasks.map(task => [task.id, task.title]));
    const people = data.people.map(item => {
      const own = data.tasks.filter(task => task.ownerId === item.id);
      const c = { todo: own.filter(t => t.status === 'todo').length, doing: own.filter(t => t.status === 'doing').length, done: own.filter(t => t.status === 'done').length };
      const total = c.todo + c.doing + c.done;
      return { ...item, counts: c, total, percent: total ? Math.round(c.done / total * 100) : 0, doing: own.filter(t => t.status === 'doing'), last: lastBy.get(item.id) };
    });
    const unassigned = data.tasks.filter(task => !task.ownerId && task.status !== 'done' && task.status !== 'cancelled');
    return { names, counts, progress, active, lanes, color, people, unassigned, taskTitle };
  }, [data]);

  const timeline = useMemo(() => {
    if (!data) return [];
    return [...data.activities].filter(item => person === 'all' || (person === UNKNOWN ? !item.personId : item.personId === person)).sort((a, b) => b.at.localeCompare(a.at));
  }, [data, person]);

  const visibleTasks = useMemo(() => {
    if (!data) return [];
    const order: Record<HrStatus, number> = { doing: 0, todo: 1, done: 2, cancelled: 3 };
    return data.tasks.filter(task => tab === 'all' || task.status === tab).sort((a, b) => order[a.status] - order[b.status] || (a.dueDate || '9999').localeCompare(b.dueDate || '9999'));
  }, [data, tab]);

  const groups: { key: string; items: HrActivity[] }[] = [];
  for (const item of timeline.slice(0, shown)) { const key = dayKey(item.at); const last = groups[groups.length - 1]; if (last?.key === key) last.items.push(item); else groups.push({ key, items: [item] }); }

  return <div className="page hr-page">
    <div className="page-heading">
      <div><div className="page-meta-line">Dành cho Nhân sự · Chế độ chỉ xem</div><h1>Ai đang làm gì, việc đến đâu.</h1><p>Toàn cảnh hoạt động của nhóm theo thời gian và theo từng người. Trang này chỉ đọc, không thay đổi công việc nào.</p></div>
      <div className="hr-source" role="group" aria-label="Nguồn dữ liệu">{sources.map(item => { const disabled = item.id === 'workspace' && !canUseWorkspace; return <button key={item.id} type="button" className={sourceId === item.id ? 'active' : ''} aria-pressed={sourceId === item.id} disabled={disabled} title={disabled ? 'Mở không gian làm việc để xem dữ liệu thật' : item.description} onClick={() => { chose.current = true; setSourceId(item.id); }}>{item.label}</button>; })}</div>
    </div>
    {data?.isSample && <div className="hr-sample-banner" role="note"><span className="tag lilac">DỮ LIỆU MẪU</span><span>{source.id === 'workspace' ? 'Dữ liệu giả lập từ workspace dùng thử, không phải hồ sơ nhân viên thật.' : 'Nhóm và hoạt động dưới đây là hư cấu, dùng để xem trước khi kết nối Slack, Discord, Trello thật.'}</span></div>}
    {error && <div className="error-box" role="alert">{error}</div>}
    {!data && !error && <div className="loading"><span className="spinner"/>Đang tải dữ liệu…</div>}
    {data && view && <>
      <section className="hr-overview panel" aria-label="Tổng quan">
        <div className="hr-progress"><div className="hr-progress-top"><strong>Tiến độ chung</strong><span>{view.counts.done}/{view.active} việc đã xong</span></div><div className="hr-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={view.progress} aria-label="Tỉ lệ việc đã xong"><span className="done" style={{ width: `${view.active ? view.counts.done / view.active * 100 : 0}%` }}/><span className="doing" style={{ width: `${view.active ? view.counts.doing / view.active * 100 : 0}%` }}/></div><b className="hr-percent">{view.progress}%</b></div>
        <div className="hr-stats">
          <button type="button" onClick={() => { setTab('todo'); jump('hr-tasks'); }}><span className="hr-chip todo">Chưa làm</span><strong>{view.counts.todo}</strong><small>{view.unassigned.length ? `${view.unassigned.length} việc chưa có người nhận` : 'Đều đã có người nhận'}</small></button>
          <button type="button" onClick={() => { setTab('doing'); jump('hr-tasks'); }}><span className="hr-chip doing">Đang làm</span><strong>{view.counts.doing}</strong><small>{view.counts.waiting ? `${view.counts.waiting} việc đang phải chờ` : 'Không việc nào phải chờ'}</small></button>
          <button type="button" onClick={() => { setTab('done'); jump('hr-tasks'); }}><span className="hr-chip done">Đã xong</span><strong>{view.counts.done}</strong><small>{view.counts.cancelled ? `Không tính ${view.counts.cancelled} việc đã hủy` : 'Không có việc bị hủy'}</small></button>
        </div>
      </section>

      {hub.session && <section className="hr-section" id="hr-review">
        <div className="section-title"><h2>Chờ HR duyệt</h2><small className="muted">{pendingProposals.length} đề xuất</small></div>
        <div className="panel hr-review">
          {pendingProposals.length === 0
            ? <p className="hr-muted hr-empty">Không có đề xuất nào đang chờ. <Link href="/inbox" className="link-button">Mở Hộp thư</Link></p>
            : <>
              <p className="hr-review-note">Các đề xuất dưới đây chưa thay đổi công việc. HR hoặc người phụ trách cần duyệt trong Hộp thư trước khi chúng trở thành task và đồng bộ sang Trello.</p>
              <ul className="hr-review-list">
                {pendingProposals.slice(0, 5).map(proposal => <li key={proposal.id}>
                  <div><strong>{proposal.title}</strong><small>{operationLabel[proposal.operation] || 'Đề xuất cần kiểm tra'} · {proposal.evidence.length} nguồn</small></div>
                  <Link href="/inbox" className="button secondary">Duyệt trong Hộp thư</Link>
                </li>)}
              </ul>
              {pendingProposals.length > 5 && <Link href="/inbox" className="link-button">Xem tất cả {pendingProposals.length} đề xuất</Link>}
            </>}
        </div>
      </section>}

      <section className="hr-section">
        <div className="section-title"><h2>Ai đang làm gì</h2><small className="muted">{view.people.length} người</small></div>
        <div className="hr-people">{view.people.map(item => <article key={item.id} className="panel hr-person">
          <div className="hr-person-head"><span className="hr-avatar" style={{ background: view.color(item.id) }}>{initial(item.name)}</span><div><strong>{item.name}</strong>{item.role && <small>{item.role}</small>}</div><span className="hr-person-actions"><button type="button" className="link-button" onClick={() => { setPerson(item.id); setShown(PAGE); jump('hr-activity'); }}>Xem hoạt động</button>{source.id === 'workspace' && <a className="link-button" href={`/api/v1/calendar/ics?person_id=${encodeURIComponent(item.id)}`} download="followthrough-lich-ca-nhan.ics">Lịch</a>}</span></div>
          <div className="hr-person-counts"><span><b>{item.counts.todo}</b> chưa làm</span><span><b>{item.counts.doing}</b> đang làm</span><span><b>{item.counts.done}</b> đã xong</span></div>
          <div className="hr-bar small"><span className="done" style={{ width: `${item.total ? item.counts.done / item.total * 100 : 0}%` }}/><span className="doing" style={{ width: `${item.total ? item.counts.doing / item.total * 100 : 0}%` }}/></div>
          {item.doing.length > 0 ? <ul className="hr-person-doing">{item.doing.slice(0, 2).map(task => <li key={task.id}>{task.title}{task.waiting && <span className="hr-waiting">đang chờ</span>}</li>)}</ul> : <p className="hr-muted">Không có việc đang làm.</p>}
          <p className="hr-last">{item.last ? <>Gần nhất · {dateOnly(dayKey(item.last.at))} {timeOf(item.last.at)}: {item.last.summary}</> : 'Chưa có hoạt động ghi nhận.'}</p>
        </article>)}
        {view.unassigned.length > 0 && <article className="panel hr-person hr-unassigned"><div className="hr-person-head"><span className="hr-avatar neutral">?</span><div><strong>Chưa có người nhận</strong><small>Cần trưởng nhóm phân công</small></div></div><ul className="hr-person-doing">{view.unassigned.map(task => <li key={task.id}>{task.title}</li>)}</ul></article>}
        </div>
      </section>

      <section className="hr-section" id="hr-activity">
        <div className="section-title"><h2>Dòng thời gian hoạt động</h2><label className="hr-filter">Xem theo người<select value={person} onChange={event => { setPerson(event.target.value); setShown(PAGE); }}><option value="all">Cả nhóm</option>{data.people.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}{view.lanes.includes(UNKNOWN) && <option value={UNKNOWN}>Không rõ người</option>}</select></label></div>
        <div className="hr-legend" aria-hidden="true">{view.lanes.map(id => <span key={id}><i style={{ background: view.color(id) }}/>{id === UNKNOWN ? 'Không rõ người' : view.names.get(id)}</span>)}</div>
        <div className="panel hr-timeline">
          {groups.length === 0 && <p className="hr-muted hr-empty">Chưa có hoạt động nào.</p>}
          {groups.map(group => <div key={group.key} className="hr-day"><div className="hr-day-label">{dayLabel(group.key)}</div><ol>{group.items.map(item => {
            const lane = item.personId && view.names.has(item.personId) ? item.personId : UNKNOWN;
            return <li key={item.id} className="hr-event">
              <span className="hr-lanes" aria-hidden="true">{view.lanes.map(id => <span key={id} className={`hr-lane ${id === lane ? 'on' : ''}`} style={{ ['--lane' as string]: view.color(id) }}>{id === lane && <i/>}</span>)}</span>
              <div className="hr-event-body"><p><strong style={{ color: view.color(lane) }}>{lane === UNKNOWN ? 'Hệ thống' : view.names.get(lane)}</strong> {item.summary}</p><div className="hr-event-meta"><span className={`hr-kind ${item.kind}`}>{kindText[item.kind]}</span><span>{timeOf(item.at)}</span><span>qua {channelText[item.channel]}</span>{view.taskTitle.get(item.taskId) && <span className="hr-event-task">{view.taskTitle.get(item.taskId)}</span>}</div></div>
            </li>;
          })}</ol></div>)}
          {timeline.length > shown && <button type="button" className="button secondary hr-more" onClick={() => setShown(shown + PAGE)}>Xem thêm {Math.min(PAGE, timeline.length - shown)} hoạt động cũ hơn</button>}
        </div>
      </section>

      <section className="hr-section" id="hr-tasks">
        <div className="section-title"><h2>Tất cả công việc</h2></div>
        <div className="hr-tabs" role="tablist" aria-label="Lọc theo trạng thái">{(['all', 'todo', 'doing', 'done', 'cancelled'] as const).map(key => { const count = key === 'all' ? data.tasks.length : data.tasks.filter(task => task.status === key).length; if (key === 'cancelled' && !count) return null; return <button key={key} type="button" role="tab" aria-selected={tab === key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>{key === 'all' ? 'Tất cả' : statusText[key]} <b>{count}</b></button>; })}</div>
        <div className="panel hr-table" role="table" aria-label="Danh sách công việc">
          <div className="hr-row hr-head" role="row"><span role="columnheader">Công việc</span><span role="columnheader">Người phụ trách</span><span role="columnheader">Trạng thái</span><span role="columnheader">Hạn</span><span role="columnheader">Cập nhật gần nhất</span></div>
          {visibleTasks.map((task: HrTask) => <div key={task.id} className="hr-row" role="row">
            <span role="cell" className="hr-task-title">{task.title}{task.project && <small>{task.project}</small>}</span>
            <span role="cell">{task.ownerId ? view.names.get(task.ownerId) || 'Không rõ' : <em className="hr-muted">Chưa có người nhận</em>}</span>
            <span role="cell"><span className={`hr-chip ${task.status}`}>{statusText[task.status]}</span>{task.waiting && <span className="hr-waiting">đang chờ</span>}</span>
            <span role="cell"><span className="hr-cell-label">Hạn: </span>{dateOnly(task.dueDate)}</span>
            <span role="cell"><span className="hr-cell-label">Cập nhật: </span>{dateOnly(dayKey(task.updatedAt))} {timeOf(task.updatedAt)}</span>
          </div>)}
          {visibleTasks.length === 0 && <p className="hr-muted hr-empty">Không có công việc ở trạng thái này.</p>}
        </div>
      </section>

      {hub.session && <div className="context-note"><Icon name="integrations" size={20}/><p>Trạng thái công việc HR không xác nhận rằng Trello hoặc Google Calendar đã cập nhật. <Link href="/workflow" className="link-button">Xem đồng bộ từng nơi nhận trong Luồng công việc</Link>.</p></div>}<div className="context-note"><Icon name="source" size={20}/><p>{data.note} Khi Slack, Discord hoặc Trello được kết nối bằng token thật, hoạt động từ đó cập nhật cùng các công việc chính nên bảng này giữ nguyên cách hiển thị.</p></div>
    </>}
  </div>;
}

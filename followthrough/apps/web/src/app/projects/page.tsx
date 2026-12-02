'use client';
import Link from 'next/link';
import { useState } from 'react';
import { useHub } from '@/components/workspace';
import { Icon } from '@/components/icons';
import { api, avatarTone, json, isDemoSession, type Person, type Project } from '@/lib/api';

export default function Projects() {
  const hub = useHub();
  const [projectName, setProjectName] = useState('');
  const [personName, setPersonName] = useState('');
  const [personAliases, setPersonAliases] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const isAdmin = hub.session?.person.role === 'admin';

  const addProject = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!projectName.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      await api<Project>('/v1/projects', json({ name: projectName.trim() }));
      setProjectName('');
      await hub.refresh();
      hub.notify('Đã thêm dự án mới vào không gian làm việc.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const addPerson = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!personName.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      const aliases = personAliases
        .split(',')
        .map(item => item.trim())
        .filter(Boolean);
      await api<Person>('/v1/people', json({ display_name: personName.trim(), aliases }));
      setPersonName('');
      setPersonAliases('');
      await hub.refresh();
      hub.notify('Đã thêm thành viên vào không gian; có thể gán việc hoặc nhận diện trong hội thoại.');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <div className="page-meta-line">Cô lập dự án &amp; thành viên theo không gian</div>
          <h1>Dự án</h1>
          <p>Cam kết, tiến độ và điều đang chờ trong đúng ngữ cảnh.</p>
        </div>
      </div>

      {error && (
        <div className="error-box" role="alert">
          {error}
        </div>
      )}

      <div className="project-grid">
        {hub.projects.map(project => {
          const tasks = hub.tasks.filter(
            task => task.project_id === project.id && task.status !== 'cancelled',
          );
          const done = tasks.filter(task => task.status === 'done').length;
          return (
            <article className="project-card panel" key={project.id}>
              <div className="project-card-top">
                <Icon name="projects" size={20} />
                <span className="tag neutral">
                  {isDemoSession(hub.session)
                    ? 'DỰ ÁN GIẢ LẬP'
                    : hub.session?.kind === 'public_trial'
                      ? 'DỰ ÁN CỦA NHÓM'
                      : hub.session?.kind === 'showcase'
                        ? 'DỰ ÁN SHOWCASE'
                        : 'DỰ ÁN KHÔNG GIAN RIÊNG'}
                </span>
              </div>
              <h2>{project.name}</h2>
              <p>Một nguồn sự thật cho công việc và các lần cập nhật.</p>
              <div className="project-card-counts">
                <div>
                  <strong>{tasks.length}</strong>
                  <span>Công việc</span>
                </div>
                <div>
                  <strong>{tasks.filter(task => task.status === 'blocked').length}</strong>
                  <span>Đang chờ</span>
                </div>
                <div>
                  <strong>{done}</strong>
                  <span>Hoàn thành</span>
                </div>
              </div>
              <div className="progress-track">
                <span style={{ width: `${tasks.length ? (done / tasks.length) * 100 : 0}%` }} />
              </div>
              <Link className="button secondary wide" href="/tasks">
                Mở bảng công việc <Icon name="arrow" size={16} />
              </Link>
              <a
                className="button secondary wide"
                href={`/api/v1/projects/${encodeURIComponent(project.id)}/handover.md`}
                download={`ban-giao-${project.id.slice(0, 8)}.md`}
              >
                Tải bản bàn giao (.md) <Icon name="source" size={16} />
              </a>
            </article>
          );
        })}
      </div>

      <div className="project-grid workspace-directory">
        <section className="project-card panel">
          <h2>Thành viên trong không gian ({hub.people.length})</h2>
          <p>
            {isAdmin
              ? 'Thêm đồng nghiệp, khách hàng hoặc đối tác để AI và bảng công việc nhận diện đúng người phụ trách.'
              : 'Thành viên mới tham gia qua mã mời; quản trị viên quản lý danh sách bổ sung trực tiếp.'}
          </p>
          <div className="people-chips">
            {hub.people.map(person => (
              <span className="person-chip" key={person.id}>
                <span className={`avatar ${avatarTone(person.display_name)}`}>{person.display_name.slice(0, 1)}</span>
                <strong>{person.display_name}</strong>
                {person.aliases && person.aliases.length > 1 && (
                  <small>({person.aliases.slice(0, 3).join(', ')})</small>
                )}
              </span>
            ))}
          </div>
          {isAdmin && (
            <form className="inline-add-form" onSubmit={addPerson}>
              <div className="form-two">
                <label>
                  Tên hiển thị
                  <input
                    value={personName}
                    disabled={busy}
                    onChange={event => setPersonName(event.target.value)}
                    maxLength={120}
                    placeholder="Ví dụ: Minh, Chị Lan, Anh Hoàng"
                  />
                </label>
                <label>
                  Biệt danh / tên viết tắt (tùy chọn)
                  <input
                    value={personAliases}
                    disabled={busy}
                    onChange={event => setPersonAliases(event.target.value)}
                    maxLength={200}
                    placeholder="Ví dụ: minh, lead-qr"
                  />
                </label>
              </div>
              <button
                type="submit"
                className="button primary small"
                disabled={busy || !personName.trim()}
              >
                <Icon name="plus" size={15} />
                Thêm thành viên
              </button>
            </form>
          )}
        </section>

        <section className="project-card panel">
          <h2>{isAdmin ? 'Tạo dự án mới' : 'Phạm vi dự án'}</h2>
          <p>Mỗi dự án cô lập danh sách công việc và nguồn hội thoại riêng biệt trong không gian của bạn.</p>
          {isAdmin ? (
            <form className="inline-add-form" onSubmit={addProject}>
              <label>
                Tên dự án
                <input
                  value={projectName}
                  disabled={busy}
                  onChange={event => setProjectName(event.target.value)}
                  maxLength={160}
                  placeholder="Ví dụ: Vận hành Thanh toán Tết 2027"
                />
              </label>
              <button
                type="submit"
                className="button secondary small"
                disabled={busy || !projectName.trim()}
              >
                <Icon name="plus" size={15} />
                Tạo dự án
              </button>
            </form>
          ) : (
            <p className="small-text muted">Chỉ quản trị viên workspace có thể tạo dự án mới.</p>
          )}
        </section>
      </div>

      <div className="context-note">
        <Icon name="link" size={18} />
        <p>
          Công việc chỉ được đối chiếu trong đúng không gian và dự án. Tên giống nhau không có
          nghĩa là cùng một việc.
        </p>
      </div>
    </div>
  );
}

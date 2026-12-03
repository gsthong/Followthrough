'use client';
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { api, json, inviteErrors, ApiError, type Session, type Ready, type Task, type Person, type Project, type Proposal, type Brief, type Integration, type Scenario, type Decision, type SourceItem, type WorkspaceTemplate } from '@/lib/api';
type Hub = {
  session: Session | null; ready: Ready | null; tasks: Task[]; people: Person[]; projects: Project[]; proposals: Proposal[]; integrations: Integration[]; scenarios: Scenario[]; decisions: Decision[]; sources: SourceItem[]; brief: Brief | null;
  loading: boolean; error: string; toast: string; liveStream: 'connected' | 'polling'; notify: (value: string) => void; refresh: () => Promise<void>; start: () => Promise<boolean>; logout: () => Promise<void>; reset: () => Promise<void>; switchPerson: (personId: string) => Promise<void>; issueColleagueToken: (personId: string) => Promise<string | null>; generation: number;
  createWorkspace: (workspaceName: string, displayName: string, template?: WorkspaceTemplate) => Promise<string>; join: (code: string, displayName: string) => Promise<string>; rejoin: (personalCode: string) => Promise<string>; personalCode: string; clearPersonalCode: () => void;
};
const Context = createContext<Hub | null>(null);
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null); const [ready, setReady] = useState<Ready | null>(null); const [tasks, setTasks] = useState<Task[]>([]); const [people, setPeople] = useState<Person[]>([]); const [projects, setProjects] = useState<Project[]>([]); const [proposals, setProposals] = useState<Proposal[]>([]); const [integrations, setIntegrations] = useState<Integration[]>([]); const [scenarios, setScenarios] = useState<Scenario[]>([]); const [decisions, setDecisions] = useState<Decision[]>([]); const [sources, setSources] = useState<SourceItem[]>([]); const [brief, setBrief] = useState<Brief | null>(null);
  const [loading, setLoading] = useState(true); const [error, setError] = useState(''); const [toast, setToast] = useState(''); const [liveStream, setLiveStream] = useState<'connected' | 'polling'>('polling'); const [generation, setGeneration] = useState(0); const [personalCode, setPersonalCode] = useState(''); const version = useRef(0); const identity = useRef('');
  const refresh = useCallback(async () => {
    const current = version.current;
    const s = await api<Session>('/v1/session');
    if (current !== version.current) return;
    const [t, p, projects, proposals, integrations, scenarios, decisions, sources, brief] = await Promise.all([
      api<{ items: Task[] }>('/v1/tasks'), api<{ items: Person[] }>('/v1/people'), api<{ items: Project[] }>('/v1/projects'), api<{ items: Proposal[] }>('/v1/proposals'), api<{ items: Integration[] }>('/v1/integrations'), api<{ items: Scenario[] }>('/v1/demo/scenarios').catch(error => { if (error.status === 403) return { items: [] }; throw error; }), api<{ items: Decision[] }>('/v1/decisions'), api<{ items: SourceItem[] }>('/v1/sources'), api<Brief>('/v1/briefs/today'),
    ]);
    if (current !== version.current) return;
    const nextIdentity = `${s.workspace.id}:${s.person.id}`;
    if (identity.current !== nextIdentity) { setPersonalCode(''); identity.current = nextIdentity; }
    setSession(s); setTasks(t.items); setPeople(p.items); setProjects(projects.items); setProposals(proposals.items); setIntegrations(integrations.items); setScenarios(scenarios.items); setDecisions(decisions.items); setSources(sources.items); setBrief(brief); setError('');
  }, []);
  useEffect(() => { let active = true; api<Ready>('/ready').then(value => { if (active) setReady(value); }).catch(() => {}); refresh().catch(err => { if (active && err.status !== 401) setError(err.message); }).finally(() => { if (active) setLoading(false); }); return () => { active = false; version.current++; }; }, [refresh]);
  useEffect(() => {
    if (!session || typeof EventSource === 'undefined') { setLiveStream('polling'); return; }
    let closed = false;
    let debounceTimer: ReturnType<typeof setTimeout> | null = null;
    const source = new EventSource('/api/v1/events/stream');
    source.addEventListener('connected', () => { if (!closed) setLiveStream('connected'); });
    source.addEventListener('workspace_changed', () => {
      if (closed) return;
      if (debounceTimer) clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        if (!closed && typeof document !== 'undefined' && document.visibilityState === 'visible') {
          refresh().catch(() => {});
        }
      }, 250);
    });
    source.onerror = () => { if (!closed) setLiveStream('polling'); };
    return () => {
      closed = true;
      if (debounceTimer) clearTimeout(debounceTimer);
      source.close();
    };
  }, [session?.workspace.id, refresh]);
  useEffect(() => {
    if (!session || liveStream === 'connected') return;
    const timer = setInterval(() => {
      if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
        refresh().catch(() => { setError('Đồng bộ đang gián đoạn. Dữ liệu đang hiển thị có thể đã cũ; hãy thử kết nối lại.'); });
      }
    }, 8000);
    return () => clearInterval(timer);
  }, [session, liveStream, refresh]);
  const starting = useRef<Promise<boolean> | null>(null);
  const start = (): Promise<boolean> => {
    if (starting.current) return starting.current;
    const current = ++version.current;
    setLoading(true); setError('');
    const request = (async () => { try { await api<Session>('/v1/sessions/demo', json({})); if (current !== version.current) return false; await refresh(); if (current !== version.current) return false; setToast('Đã tạo không gian giả lập riêng cho phiên của bạn.'); return true; } catch (err) { if (current === version.current) setError((err as Error).message); return false; } finally { starting.current = null; if (current === version.current) setLoading(false); } })();
    starting.current = request;
    return request;
  };
  // Returns '' on success, otherwise a Vietnamese message for the form (never throws).
  const enter = async (path: string, body: unknown, toast: string): Promise<string> => {
    const current = ++version.current; setError(''); setPersonalCode('');
    try { const result = await api<Session & { personal_code?: string }>(path, json(body)); if (current !== version.current) return ''; await refresh(); if (current !== version.current) return ''; if (result.personal_code) setPersonalCode(result.personal_code); setToast(toast); return ''; }
    catch (err) { const code = err instanceof ApiError ? err.code : ''; return inviteErrors[code] || (err as Error).message; }
  };
  const createWorkspace = (workspaceName: string, displayName: string, template?: WorkspaceTemplate) => enter('/v1/workspaces/public', { workspace_name: workspaceName, display_name: displayName, ...(template && template !== 'general' ? { template } : {}) }, 'Đã tạo workspace. Gửi mã mời để người khác cùng vào.');
  const join = (code: string, displayName: string) => enter('/v1/join', { code, display_name: displayName }, 'Đã vào workspace.');
  const rejoin = (code: string) => enter('/v1/rejoin', { personal_code: code }, 'Đã vào lại workspace bằng mã cá nhân.');
  const clear = () => { version.current++; identity.current = ''; setPersonalCode(''); setSession(null); setLiveStream('polling'); setTasks([]); setPeople([]); setProjects([]); setProposals([]); setScenarios([]); setDecisions([]); setSources([]); setIntegrations([]); setBrief(null); setGeneration(value => value + 1); };
  const logout = async () => { try { await api('/v1/session/logout', { method: 'POST' }); clear(); setToast('Đã đăng xuất. Phiên máy chủ đã bị thu hồi.'); } catch (err) { setError((err as Error).message); } };
  const reset = async () => { if (!session) return; setPersonalCode(''); setLoading(true); try { await api(`/v1/workspaces/${session.workspace.id}/demo/reset`, json({})); version.current++; setGeneration(value => value + 1); await refresh(); setToast('Đã đặt lại dữ liệu giả lập trong không gian của bạn.'); } catch (err) { setError((err as Error).message); } finally { setLoading(false); } };
  const switchPerson = async (personId: string) => { if (!session?.synthetic || !personId) return; setPersonalCode(''); try { const next = await api<Session>('/v1/session/switch-person', json({ person_id: personId })); setSession(next); await refresh(); setToast(`Đã chuyển góc nhìn sang ${next.person.display_name}.`); } catch (err) { setError((err as Error).message); } };
  const issueColleagueToken = async (personId: string) => { if (!session || !personId || (!session.synthetic && session.person.role !== 'admin')) return null; try { const res = await api<{ token: string; person: Person }>('/v1/session/colleague-token', json({ person_id: personId })); return res.token; } catch (err) { setError((err as Error).message); return null; } };
  return <Context.Provider value={{ session, ready, tasks, people, projects, proposals, integrations, scenarios, decisions, sources, brief, loading, error, toast, liveStream, notify: setToast, refresh, start, logout, reset, switchPerson, issueColleagueToken, generation, createWorkspace, join, rejoin, personalCode, clearPersonalCode: () => setPersonalCode('') }}>{children}</Context.Provider>;
}
export function useHub() { const context = useContext(Context); if (!context) throw new Error('WorkspaceProvider missing'); return context; }

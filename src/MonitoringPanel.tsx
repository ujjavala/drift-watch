import { useEffect, useState } from 'react';
import { Activity, Clock3, Plus, Trash2 } from 'lucide-react';
import './monitoring.css';

type Schedule = { enabled: boolean; interval_minutes: number; next_run_at: string | null; last_run_at: string | null };
type Team = { id: string; name: string };
type Route = { id: string; team_name: string; recipient: string; enabled: boolean };
type Run = { id: string; trigger: string; status: string; started_at: string; finished_at: string | null; findings_count: number; suppressed_count: number; routed_count: number; unrouted_count: number; error: string };

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const csrf = document.cookie.split('; ').find((value) => value.startsWith('dw_csrf='))?.split('=')[1];
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...(init?.headers as Record<string, string> | undefined) };
  if (csrf) headers['X-CSRF-Token'] = csrf;
  const response = await fetch(url, { ...init, credentials: 'include', headers });
  if (!response.ok) throw new Error((await response.json()).detail || 'Request failed');
  return response.status === 204 ? undefined as T : response.json();
}

export function MonitoringPanel() {
  const [schedule, setSchedule] = useState<Schedule>({ enabled: false, interval_minutes: 60, next_run_at: null, last_run_at: null });
  const [teams, setTeams] = useState<Team[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [teamName, setTeamName] = useState('');
  const [recipient, setRecipient] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const refresh = async () => {
    try {
      const [nextSchedule, nextTeams, nextRoutes, nextRuns] = await Promise.all([
        request<Schedule>('/api/monitoring/schedule'),
        request<Team[]>('/api/teams'),
        request<Route[]>('/api/monitoring/routes'),
        request<Run[]>('/api/monitoring/runs'),
      ]);
      setSchedule(nextSchedule);
      setTeams(nextTeams);
      setRoutes(nextRoutes);
      setRuns(nextRuns);
      setTeamName((current) => current || nextTeams[0]?.name || '');
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not load monitoring settings');
    }
  };

  useEffect(() => { void refresh(); }, []);

  const saveSchedule = async () => {
    setBusy(true);
    setNotice('');
    try {
      setSchedule(await request<Schedule>('/api/monitoring/schedule', {
        method: 'PUT', body: JSON.stringify(schedule),
      }));
      setNotice(schedule.enabled ? 'Scheduled monitoring enabled.' : 'Scheduled monitoring paused.');
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not save schedule');
    } finally { setBusy(false); }
  };

  const runNow = async () => {
    setBusy(true);
    setNotice('');
    try {
      const run = await request<Run>('/api/monitoring/run', { method: 'POST' });
      await refresh();
      setNotice(`Monitoring ${run.status}: ${run.findings_count} findings checked, ${run.suppressed_count} dismissed signals suppressed, ${run.routed_count} new stakeholder routes.`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not run monitoring');
    } finally { setBusy(false); }
  };

  const addRoute = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!teamName || !recipient.trim()) return;
    setBusy(true);
    setNotice('');
    try {
      await request<Route>('/api/monitoring/routes', {
        method: 'POST', body: JSON.stringify({ team_name: teamName, recipient: recipient.trim() }),
      });
      setRecipient('');
      await refresh();
      setNotice(`New findings affecting ${teamName} will be routed in-app to ${recipient.trim()}.`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not add stakeholder route');
    } finally { setBusy(false); }
  };

  const removeRoute = async (route: Route) => {
    setBusy(true);
    setNotice('');
    try {
      await request<void>(`/api/monitoring/routes/${route.id}`, { method: 'DELETE' });
      await refresh();
      setNotice(`Removed the route for ${route.recipient}.`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not remove stakeholder route');
    } finally { setBusy(false); }
  };

  return <div className="monitoring-page">
    {notice && <div className="workspace-notice" role="status">{notice}</div>}
    <div className="monitoring-grid">
      <section className="panel monitoring-card">
        <div className="panel-head"><div><div className="section-title"><Clock3 size={16}/> Scheduled monitoring</div><p>A dedicated worker runs the deterministic scan and routing cycle.</p></div></div>
        <label className="monitoring-toggle"><input type="checkbox" checked={schedule.enabled} onChange={(event) => setSchedule({ ...schedule, enabled: event.target.checked })}/> Enable scheduled runs</label>
        <label className="monitoring-field">Run interval
          <select value={schedule.interval_minutes} onChange={(event) => setSchedule({ ...schedule, interval_minutes: Number(event.target.value) })}>
            <option value={15}>Every 15 minutes</option><option value={30}>Every 30 minutes</option>
            <option value={60}>Every hour</option><option value={360}>Every 6 hours</option>
            <option value={1440}>Daily</option><option value={10080}>Weekly</option>
          </select>
        </label>
        <div className="monitoring-actions"><button className="btn btn-primary" onClick={() => void saveSchedule()} disabled={busy}>Save schedule</button><button className="btn btn-light" onClick={() => void runNow()} disabled={busy}><Activity size={15}/> Run now</button></div>
        <div className="monitoring-meta"><span>Next run <b>{schedule.next_run_at ? new Date(schedule.next_run_at).toLocaleString() : 'Not scheduled'}</b></span><span>Last scheduled run <b>{schedule.last_run_at ? new Date(schedule.last_run_at).toLocaleString() : 'None yet'}</b></span></div>
      </section>

      <section className="panel monitoring-card">
        <div className="panel-head"><div><div className="section-title"><Plus size={16}/> Stakeholder routing</div><p>Configure stakeholder contacts by team. Monitoring creates a routed-assignment record and audit event for each newly matched open finding/contact pair. If exactly one contact matches and no owner is set, that contact label becomes the finding owner.</p></div></div>
        <form className="monitoring-route-form" onSubmit={(event) => void addRoute(event)}>
          <label className="monitoring-field">Affected team
            <select required value={teamName} onChange={(event) => setTeamName(event.target.value)}>{teams.map((team) => <option value={team.name} key={team.id}>{team.name}</option>)}</select>
          </label>
          <label className="monitoring-field">Stakeholder name or contact
            <input required minLength={2} maxLength={320} value={recipient} onChange={(event) => setRecipient(event.target.value)} placeholder="e.g. Platform lead or lead@example.com"/>
          </label>
          <button className="btn btn-primary" disabled={busy || !teams.length}><Plus size={15}/> Add route</button>
        </form>
        <div className="monitoring-routes">{routes.map((route) => <div className="monitoring-route" key={route.id}><span><b>{route.team_name}</b><small>→ {route.recipient}</small></span><button className="icon-btn" title={`Remove route for ${route.recipient}`} disabled={busy} onClick={() => void removeRoute(route)}><Trash2 size={15}/></button></div>)}{!routes.length && <p className="management-empty">No stakeholder routes configured. Add a route to enable assignment.</p>}</div>
      </section>
    </div>

    <section className="panel monitoring-card monitoring-runs">
      <div className="panel-head"><div><div className="section-title">Recent monitoring runs</div><p>Run history includes manual, scheduled and OpenClaw-triggered cycles.</p></div></div>
      {runs.map((run) => <article className="monitoring-run" key={run.id}><div><b>{run.status}</b><small>{run.trigger} · {new Date(run.started_at).toLocaleString()}</small>{run.error && <small className="monitoring-error">{run.error}</small>}</div><span>{run.findings_count} findings</span><span>{run.suppressed_count} suppressed</span><span>{run.routed_count} routed</span><span>{run.unrouted_count} unrouted</span></article>)}
      {!runs.length && <p className="management-empty">No monitoring runs yet. Run one now or enable a schedule.</p>}
    </section>
  </div>;
}

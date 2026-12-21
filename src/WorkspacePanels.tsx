import { useEffect, useState } from 'react';
import { Download, FileText, Plus, Upload } from 'lucide-react';

type Team = { id: string; name: string; description: string };
type Initiative = { id: string; name: string; summary: string; status: string; owner: string; team_id: string | null; team: string };
type Evidence = { id: string; title: string; kind: string; team: string; initiative_id: string | null; source_url: string; author: string; content: string; created_at: string };
type JiraSyncResult = { project_key: string; fetched: number; created: number; updated: number; unchanged: number; write_back: boolean };
const request = async <T,>(url: string, init?: RequestInit): Promise<T> => {
  const csrf = document.cookie.split('; ').find((value) => value.startsWith('dw_csrf='))?.split('=')[1];
  const headers: Record<string, string> = { ...(init?.headers as Record<string, string> | undefined) };
  if (csrf) headers['X-CSRF-Token'] = csrf;
  if (init?.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const response = await fetch(url, { ...init, credentials: 'include', headers });
  if (!response.ok) throw new Error((await response.json()).detail || 'Request failed');
  return response.status === 204 ? undefined as T : response.json();
};

export function TeamsInitiativesPanel({ onChange }: { onChange: () => Promise<void> }) {
  const [teams, setTeams] = useState<Team[]>([]);
  const [initiatives, setInitiatives] = useState<Initiative[]>([]);
  const [ownerDrafts, setOwnerDrafts] = useState<Record<string, string>>({});
  const [teamName, setTeamName] = useState('');
  const [teamDescription, setTeamDescription] = useState('');
  const [initiativeName, setInitiativeName] = useState('');
  const [initiativeSummary, setInitiativeSummary] = useState('');
  const [initiativeOwner, setInitiativeOwner] = useState('');
  const [teamId, setTeamId] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = async () => {
    try {
      const [teamRows, initiativeRows] = await Promise.all([
        request<Team[]>('/api/teams'), request<Initiative[]>('/api/initiatives'),
      ]);
      setTeams(teamRows);
      setInitiatives(initiativeRows);
      setOwnerDrafts((current) => Object.fromEntries(initiativeRows.map((row) => [row.id, current[row.id] ?? row.owner])));
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not load workspace');
    }
  };
  useEffect(() => { void refresh(); }, []);

  const createTeam = async (event: React.FormEvent) => {
    event.preventDefault();
    try {
      await request('/api/teams', { method: 'POST', body: JSON.stringify({ name: teamName, description: teamDescription }) });
      setTeamName(''); setTeamDescription(''); setNotice('Team created.'); await refresh(); await onChange();
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not create team'); }
  };
  const createInitiative = async (event: React.FormEvent) => {
    event.preventDefault();
    try {
      await request('/api/initiatives', { method: 'POST', body: JSON.stringify({ name: initiativeName, summary: initiativeSummary, owner: initiativeOwner || null, team_id: teamId || null }) });
      setInitiativeName(''); setInitiativeSummary(''); setInitiativeOwner(''); setTeamId(''); setNotice('Initiative created.'); await refresh(); await onChange();
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not create initiative'); }
  };
  const updateInitiative = async (id: string, patch: Partial<Pick<Initiative, 'status' | 'owner' | 'team_id'>>) => {
    try {
      await request(`/api/initiatives/${id}`, { method: 'PATCH', body: JSON.stringify(patch) });
      if (patch.owner !== undefined) setOwnerDrafts((current) => ({ ...current, [id]: patch.owner || '' }));
      await refresh(); await onChange();
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not update initiative'); }
  };

  return <div className="workspace-panels">
    {notice && <div className="workspace-notice" role="status">{notice}</div>}
    <div className="management-grid">
      <section className="panel management-panel">
        <div className="panel-head"><div><div className="section-title">Teams</div><p>Owners and groups in this organisation</p></div></div>
        <form className="inline-form" onSubmit={createTeam}>
          <input required minLength={2} maxLength={160} placeholder="Team name" value={teamName} onChange={(event) => setTeamName(event.target.value)} />
          <input maxLength={2000} placeholder="Description (optional)" value={teamDescription} onChange={(event) => setTeamDescription(event.target.value)} />
          <button className="btn btn-primary"><Plus size={15} /> Add team</button>
        </form>
        {teams.map((team) => <div className="management-row" key={team.id}><b>{team.name}</b><span>{team.description || 'No description'}</span></div>)}
        {!teams.length && <p className="management-empty">Create a team or load the optional demo organisation.</p>}
      </section>
      <section className="panel management-panel">
        <div className="panel-head"><div><div className="section-title">Initiatives</div><p>Products, programs and work being delivered</p></div></div>
        <form className="stacked-form" onSubmit={createInitiative}>
          <input required minLength={2} maxLength={200} placeholder="Initiative name" value={initiativeName} onChange={(event) => setInitiativeName(event.target.value)} />
          <textarea maxLength={10000} placeholder="What is being built? Add context for intelligence scans." value={initiativeSummary} onChange={(event) => setInitiativeSummary(event.target.value)} />
          <input maxLength={320} placeholder="Owner (optional)" value={initiativeOwner} onChange={(event) => setInitiativeOwner(event.target.value)} />
          <select value={teamId} onChange={(event) => setTeamId(event.target.value)}><option value="">Choose owning team</option>{teams.map((team) => <option value={team.id} key={team.id}>{team.name}</option>)}</select>
          <button className="btn btn-primary"><Plus size={15} /> Add initiative</button>
        </form>
        {initiatives.map((initiative) => <div className="management-row initiative-row" key={initiative.id}>
          <div className="initiative-fields"><b>{initiative.name}</b><span>{initiative.summary || 'No description'}</span>
            <div className="initiative-edit-row"><input aria-label={`Owner for ${initiative.name}`} placeholder="Owner" value={ownerDrafts[initiative.id] ?? initiative.owner} onChange={(event) => setOwnerDrafts((current) => ({ ...current, [initiative.id]: event.target.value }))} onBlur={(event) => { if (event.target.value !== initiative.owner) void updateInitiative(initiative.id, { owner: event.target.value }); }} />
              <select aria-label={`Team for ${initiative.name}`} value={initiative.team_id || ''} onChange={(event) => void updateInitiative(initiative.id, { team_id: event.target.value || null })}><option value="">Unassigned</option>{teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}</select>
            </div>
          </div>
          <select aria-label={`Status for ${initiative.name}`} value={initiative.status} onChange={(event) => void updateInitiative(initiative.id, { status: event.target.value })}><option>Proposed</option><option>Active</option><option>Paused</option><option>Completed</option><option>Cancelled</option></select>
        </div>)}
        {!initiatives.length && <p className="management-empty">Add an initiative and attach it to a team.</p>}
      </section>
    </div>
  </div>;
}

export function EvidenceLibraryPanel({ onUpload, isAdmin, isDemo = false }: { onUpload: () => Promise<void>; isAdmin: boolean; isDemo?: boolean }) {
  const [items, setItems] = useState<Evidence[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [initiatives, setInitiatives] = useState<Initiative[]>([]);
  const [team, setTeam] = useState('Unassigned');
  const [initiativeId, setInitiativeId] = useState('');
  const [author, setAuthor] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [jiraProjectKey, setJiraProjectKey] = useState('KAFKA');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    try {
      const [evidenceRows, teamRows, initiativeRows] = await Promise.all([
        request<Evidence[]>('/api/evidence'), request<Team[]>('/api/teams'), request<Initiative[]>('/api/initiatives'),
      ]);
      setItems(evidenceRows); setTeams(teamRows); setInitiatives(initiativeRows);
      setError('');
    } catch (problem) { setError(problem instanceof Error ? problem.message : 'Could not load evidence'); }
  };
  useEffect(() => { void refresh(); }, []);
  const upload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]; if (!file) return;
    const data = new FormData(); data.append('file', file); data.append('team', team); data.append('initiative_id', initiativeId); data.append('author', author); data.append('source_url', sourceUrl);
    setBusy(true); setError(''); setNotice('');
    try {
      await request('/api/evidence/upload', { method: 'POST', body: data });
      setAuthor(''); setSourceUrl(''); setInitiativeId(''); setTeam('Unassigned'); await refresh(); await onUpload();
    } catch (problem) { setError(problem instanceof Error ? problem.message : 'Upload failed'); }
    finally { setBusy(false); event.target.value = ''; }
  };
  const importJira = async () => {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await request<JiraSyncResult>('/api/integrations/jira/sync', {
        method: 'POST', body: JSON.stringify({ project_key: jiraProjectKey, max_results: 5 }),
      });
      await refresh(); await onUpload();
      setNotice(`${result.project_key}: ${result.created} added, ${result.updated} updated, ${result.unchanged} unchanged. Jira was not modified.`);
    } catch (problem) { setError(problem instanceof Error ? problem.message : 'Jira import failed'); }
    finally { setBusy(false); }
  };
  const loadJiraDemo = async () => {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await request<JiraSyncResult>('/api/demo/jira/load', { method: 'POST' });
      await refresh(); await onUpload();
      setNotice(`Public Apache Jira demo: ${result.created} added, ${result.updated} updated, ${result.unchanged} unchanged. Jira was not modified.`);
    } catch (problem) { setError(problem instanceof Error ? problem.message : 'Jira demo could not be loaded'); }
    finally { setBusy(false); }
  };
  return <section className="panel evidence-library">
    <div className="panel-head"><div><div className="section-title">Source evidence <span className="count-pill">{items.length}</span></div><p>Uploaded files and public Jira issue summaries indexed by DriftWatch</p></div></div>
    <div className="evidence-upload-fields"><select aria-label="Evidence team" value={team} onChange={(event) => setTeam(event.target.value)}><option>Unassigned</option>{teams.map((item) => <option key={item.id}>{item.name}</option>)}</select>
      <select aria-label="Linked initiative" value={initiativeId} onChange={(event) => setInitiativeId(event.target.value)}><option value="">No initiative link</option>{initiatives.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
      <input maxLength={320} placeholder="Author (optional)" value={author} onChange={(event) => setAuthor(event.target.value)} />
      <input type="url" maxLength={2048} placeholder="Source URL (optional)" value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} />
      <label className="btn btn-primary upload-button"><Upload size={15} />{busy ? 'Uploading…' : 'Upload TXT / Markdown'}<input type="file" accept=".txt,.md,.markdown" disabled={busy} onChange={upload} /></label>
      {isAdmin && <><input aria-label="Public Apache Jira project key" maxLength={15} value={jiraProjectKey} onChange={(event) => setJiraProjectKey(event.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 15))} />
        <button className="btn btn-light" disabled={busy || !/^[A-Z][A-Z0-9]{1,14}$/.test(jiraProjectKey)} onClick={() => void importJira()}><Download size={15} />{busy ? 'Importing…' : 'Import 5 public Jira issues'}</button></>}
      {isDemo && <button className="btn btn-light" disabled={busy} onClick={() => void loadJiraDemo()}><Download size={15} />{busy ? 'Loading…' : 'Load public Jira demo'}</button>}
    </div>
    {(isAdmin || isDemo) && <small className="source-meta">Public Apache Jira sample. Imports up to five issue keys, summaries, statuses and timestamps; no credentials or write-back.</small>}
    {notice && <div className="workspace-notice" role="status">{notice}</div>}
    {error && <div className="workspace-notice" role="alert">{error}</div>}
    {items.map((item) => <article className="source-record" key={item.id}><div className="source-heading"><span className="qa-icon"><FileText size={16} /></span><div><b>{item.title}</b><small>{item.team} · {item.kind} · {new Date(item.created_at).toLocaleString()}</small></div></div>{item.author && <div className="source-meta">Author: {item.author}</div>}{item.source_url && <div className="source-meta">Reference: <a href={item.source_url} target="_blank" rel="noreferrer">{item.source_url}</a></div>}<p>{item.content}</p></article>)}
    {!items.length && !error && <div className="management-empty">No source material yet. Upload evidence or use the optional demo data.</div>}
  </section>;
}

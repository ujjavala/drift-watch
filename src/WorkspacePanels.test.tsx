// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EvidenceLibraryPanel } from './WorkspacePanels';

const jiraEvidence = {
  id: 'jira-1',
  title: 'KAFKA-21884: Example public issue',
  kind: 'jira',
  team: 'Unassigned',
  initiative_id: null,
  source_url: 'https://issues.apache.org/jira/browse/KAFKA-21884',
  author: '',
  content: 'Summary: Example public issue\nStatus: Open',
  created_at: '2026-12-21T12:00:00.000Z',
};

const jsonResponse = (body: unknown) => new Response(JSON.stringify(body), {
  status: 200,
  headers: { 'Content-Type': 'application/json' },
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.cookie = 'dw_csrf=; Max-Age=0; path=/';
});

describe('EvidenceLibraryPanel public Jira import', () => {
  it('lets admins import public issues and displays the saved source link', async () => {
    let imported = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      if (path === '/api/evidence') return jsonResponse(imported ? [jiraEvidence] : []);
      if (path === '/api/teams' || path === '/api/initiatives') return jsonResponse([]);
      if (path === '/api/integrations/jira/sync') {
        imported = true;
        return jsonResponse({
          project_key: 'KAFKA', fetched: 1, created: 1, updated: 0, unchanged: 0, write_back: false,
        });
      }
      throw new Error(`Unexpected request: ${path}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    document.cookie = 'dw_csrf=test-csrf; path=/';
    const onUpload = vi.fn(async () => {});

    render(<EvidenceLibraryPanel onUpload={onUpload} isAdmin />);
    await screen.findByText('No source material yet. Upload evidence or use the optional demo data.');
    fireEvent.click(screen.getByRole('button', { name: 'Import 5 public Jira issues' }));

    expect(await screen.findByText(jiraEvidence.title)).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: jiraEvidence.source_url })).toHaveAttribute('href', jiraEvidence.source_url);
    expect(screen.getByRole('status')).toHaveTextContent('1 added');
    expect(onUpload).toHaveBeenCalledOnce();

    const jiraRequest = fetchMock.mock.calls.find(([input]) => String(input) === '/api/integrations/jira/sync');
    expect(jiraRequest?.[1]?.method).toBe('POST');
    expect(JSON.parse(String(jiraRequest?.[1]?.body))).toEqual({ project_key: 'KAFKA', max_results: 5 });
    expect(jiraRequest?.[1]?.headers).toMatchObject({ 'X-CSRF-Token': 'test-csrf' });
  });

  it('does not expose the Jira import control to non-admin users', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path === '/api/evidence' || path === '/api/teams' || path === '/api/initiatives') return jsonResponse([]);
      throw new Error(`Unexpected request: ${path}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<EvidenceLibraryPanel onUpload={async () => {}} isAdmin={false} />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());

    expect(screen.queryByLabelText('Public Apache Jira project key')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Import 5 public Jira issues' })).not.toBeInTheDocument();
  });

  it('lets Northstar demo visitors load the fixed public Jira sample', async () => {
    let imported = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path === '/api/evidence') return jsonResponse(imported ? [jiraEvidence] : []);
      if (path === '/api/teams' || path === '/api/initiatives') return jsonResponse([]);
      if (path === '/api/demo/jira/load') {
        imported = true;
        return jsonResponse({
          project_key: 'KAFKA', fetched: 1, created: 1, updated: 0, unchanged: 0, write_back: false,
        });
      }
      throw new Error(`Unexpected request: ${path}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    document.cookie = 'dw_csrf=test-csrf; path=/';
    const onUpload = vi.fn(async () => {});

    render(<EvidenceLibraryPanel onUpload={onUpload} isAdmin={false} isDemo />);
    fireEvent.click(await screen.findByRole('button', { name: 'Load public Jira demo' }));

    expect(await screen.findByText(jiraEvidence.title)).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: jiraEvidence.source_url })).toHaveAttribute('href', jiraEvidence.source_url);
    expect(screen.getByRole('status')).toHaveTextContent('Public Apache Jira demo: 1 added');
    expect(screen.queryByLabelText('Public Apache Jira project key')).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([input]) => String(input) === '/api/demo/jira/load')).toBe(true);
    expect(onUpload).toHaveBeenCalledOnce();
  });
});

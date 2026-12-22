// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { NotificationPanel } from './NotificationPanel';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('NotificationPanel reopened finding notices', () => {
  it('shows the previous dismissal reason while keeping the unread actions available', async () => {
    const response = 'Reopened after linked evidence or material impact/actions changed. Previous dismissal — category: false_positive; reason: Already covered by the shared contract.';
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify([{
      id: 'notice-1',
      finding_id: 'finding-1',
      title: 'Dependency at risk: Customer Hub relies on Messaging Foundation',
      severity: 'Medium',
      status: 'Unread',
      response,
      teams: ['Customer Experience'],
      created_at: '2026-12-22T10:00:00.000Z',
    }]), { status: 200, headers: { 'Content-Type': 'application/json' } })));

    render(<NotificationPanel onChange={async () => {}} />);

    expect(await screen.findByText(response)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Acknowledge/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Dismiss/ })).toBeInTheDocument();
  });
});

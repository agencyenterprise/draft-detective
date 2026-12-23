import { act } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flush, renderInto, testQueryClient, withQueryClient } from '@/lib/test-render';
import { ReasoningMapPanel } from './project-panel';

const api = vi.hoisted(() => ({
  UserRole: { Admin: 'ADMIN' },
  getWorkflowStateApiWorkflowsWorkflowRunIdGet: vi.fn(),
  listReasoningMaps: vi.fn(),
  readReasoningMap: vi.fn(),
  readReasoningMapConversation: vi.fn(),
  generateReasoningMap: vi.fn(),
  cancelWorkflowRunEndpointApiWorkflowRunsWorkflowRunIdCancelPost: vi.fn(),
}));
vi.mock('@/lib/generated-api', () => api);
vi.mock('@/components/shared/agent-transcript', () => ({
  AgentTranscript: ({ messages }: { messages: { content: string }[] }) => <div>{messages[0]?.content}</div>,
}));
vi.mock('./map-view', () => ({ MapView: () => null }));
const session = vi.hoisted(() => ({ role: 'ADMIN', alpha: false, wide: true, query: '', redirect: vi.fn() }));
vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(session.query),
  redirect: session.redirect,
}));
vi.mock('@/lib/hooks/use-user-me', () => ({
  useUserMe: () => ({
    data: { role: session.role, show_experimental_features: session.alpha },
  }),
}));
vi.mock('@/lib/use-media-query', () => ({
  WIDE_ENOUGH_FOR_RAIL: 'rail',
  WIDE_ENOUGH_FOR_PANE: 'pane',
  useMediaQuery: () => session.wide,
}));
const view = vi.hoisted(() => ({
  overview: {
    project: { id: 'P' },
    revision: 3,
    workflow_runs: [{ run: { type: 'document_processing', status: 'completed' } }],
  },
  readOnly: false,
}));
vi.mock('@/components/results/project-view-context', () => ({ useProjectView: () => view }));

const previous = {
  ready: true,
  checked: 3,
  run: { id: 'previous', created_at: '2026-01-01', status: 'completed' },
  context: {},
};
const current = { ready: false, run: { id: 'current', status: 'running' } };
const failed = {
  ready: false,
  checked: 3,
  total: 3,
  run: {
    id: 'failed',
    created_at: '2026-01-02',
    status: 'failed',
    failure_message: 'The final review failed because the model request timed out.',
  },
};

function button(name: string) {
  return [...document.querySelectorAll('button')].find((b) => b.textContent?.trim().startsWith(name));
}

async function openTab() {
  const page = await renderInto(withQueryClient(testQueryClient(), <ReasoningMapPanel />));
  await flush();
  await flush();
  return page;
}

describe('project map actions', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    session.role = 'ADMIN';
    session.alpha = false;
    session.wide = true;
    session.query = '';
    view.readOnly = false;
    view.overview.workflow_runs[0].run.status = 'completed';
    api.listReasoningMaps.mockResolvedValue([]);
    api.readReasoningMap.mockResolvedValue({ result: { markdown: '', document_map: {} }, findings: {} });
  });

  it('redirects direct links from users without admin or alpha access, without requesting any maps', async () => {
    session.role = 'USER';
    const page = await openTab();
    expect(session.redirect).toHaveBeenCalledWith('/projects/P');
    expect(api.listReasoningMaps).not.toHaveBeenCalled();
    await page.unmount();
  });

  it('lets a user with Alpha features on read and generate maps, but not the admin-only conversation', async () => {
    session.role = 'USER';
    session.alpha = true;
    api.listReasoningMaps.mockResolvedValue([previous]);
    const page = await openTab();
    expect(session.redirect).not.toHaveBeenCalled();
    expect(api.readReasoningMap.mock.calls[0][0].path.run_id).toBe('previous');
    expect(button('Show the conversation')).toBeUndefined();
    await act(() => button('Regenerate map')?.click());
    expect(api.generateReasoningMap).toHaveBeenCalledWith({
      path: { project_id: 'P' },
      body: { revision: 3, regenerate: true },
    });
    await page.unmount();
  });

  it('opens a linked version and requests only the map selected from history', async () => {
    const latest = { ...previous, run: { ...previous.run, id: 'latest' } };
    session.query = 'run=previous';
    api.listReasoningMaps.mockResolvedValue([latest, previous]);
    const page = await openTab();
    expect(api.readReasoningMap).toHaveBeenCalledTimes(1);
    expect(api.readReasoningMap.mock.calls[0][0].path.run_id).toBe('previous');
    await act(() => button('Version 2')?.click());
    await flush();
    expect(api.readReasoningMap.mock.calls[1][0].path.run_id).toBe('latest');
    await page.unmount();
  });

  it('loads the selected version’s conversation only when opened', async () => {
    const latest = { ...previous, run: { ...previous.run, id: 'latest' } };
    session.query = 'run=previous';
    api.listReasoningMaps.mockResolvedValue([latest, previous]);
    api.readReasoningMapConversation.mockResolvedValue({
      messages: [{ type: 'human', content: 'Draft previous map' }],
    });
    const page = await openTab();
    expect(api.readReasoningMapConversation).not.toHaveBeenCalled();
    await act(() => button('Show the conversation')?.click());
    await flush();
    expect(api.readReasoningMapConversation).toHaveBeenCalledWith({
      path: { project_id: 'P', run_id: 'previous' },
      query: { revision: 3 },
    });
    expect(document.querySelector('[role="dialog"]')?.textContent).toContain('Draft previous map');
    await page.unmount();
  });

  it('selects an older version from the drawer on a narrow screen', async () => {
    session.wide = false;
    const latest = { ...previous, run: { ...previous.run, id: 'latest' } };
    api.listReasoningMaps.mockResolvedValue([latest, previous]);
    const page = await openTab();
    await act(() => button('Versions')?.click());
    await flush();
    await act(() => button('Version 1')?.click());
    await flush();
    expect(api.readReasoningMap.mock.calls.map(([request]) => request.path.run_id)).toEqual(['latest', 'previous']);
    expect(document.querySelector('[role="dialog"]')).toBeNull();
    await page.unmount();
  });

  it('follows the current conversation during regeneration without downloading an unfinished result', async () => {
    api.listReasoningMaps.mockResolvedValue([current, previous]);
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue({ cost: null });
    api.readReasoningMapConversation.mockResolvedValue({ messages: [{ type: 'human', content: 'New map' }] });
    const page = await openTab();
    await act(() => button('View running map')?.click());
    await act(() => button('Show the conversation')?.click());
    await flush();
    expect(api.readReasoningMapConversation).toHaveBeenCalledWith({
      path: { project_id: 'P', run_id: 'current' },
      query: { revision: 3 },
    });
    expect(api.readReasoningMap).toHaveBeenCalledTimes(1);
    await page.unmount();
  });

  it('shows the cost of the selected version while a replacement runs', async () => {
    const latest = { ...previous, run: { ...previous.run, id: 'latest' } };
    api.listReasoningMaps.mockResolvedValue([current, latest, previous]);
    api.readReasoningMap.mockImplementation(async ({ path }) => ({
      result: { markdown: '', document_map: {} },
      findings: {},
      cost: { total_cost_usd: path.run_id === 'latest' ? 2.25 : 1.75 },
    }));
    const page = await openTab();
    expect(page.container.querySelector('header')?.textContent).toContain('$2.25');
    await act(() => button('Version 1')?.click());
    await flush();
    expect(page.container.querySelector('header')?.textContent).toContain('$1.75');
    expect(api.getWorkflowStateApiWorkflowsWorkflowRunIdGet).not.toHaveBeenCalled();
    await page.unmount();
  });

  it('keeps the last map open after a failed replacement and lets the user inspect the failure', async () => {
    api.listReasoningMaps.mockResolvedValue([failed, previous]);
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue({ cost: { total_cost_usd: 0.55 } });
    const page = await openTab();
    expect(button('Version 1')?.getAttribute('aria-current')).toBe('page');
    expect(page.container.querySelector('[role="alert"]')?.textContent).toContain(failed.run.failure_message);
    await act(() => button('View failed run')?.click());
    await flush();
    expect(api.getWorkflowStateApiWorkflowsWorkflowRunIdGet).toHaveBeenCalledWith({
      path: { workflow_run_id: 'failed' },
      query: { include_state: false, include_messages: false },
    });
    expect(page.container.querySelector('header')?.textContent).toContain('$0.55');
    expect(api.readReasoningMap).toHaveBeenCalledTimes(1);
    await page.unmount();
  });

  it('keeps earlier failures accessible after a successful retry without numbering them as versions', async () => {
    api.listReasoningMaps.mockResolvedValue([previous, failed]);
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue({ cost: null });
    const page = await openTab();
    expect(button('Version 1')?.getAttribute('aria-current')).toBe('page');
    expect(page.container.querySelector('[role="alert"]')).toBeNull();
    await act(() => button('Failed')?.click());
    await flush();
    expect(page.container.querySelector('[role="alert"]')?.textContent).toContain(failed.run.failure_message);
    await page.unmount();
  });

  it('shows a first-run failure with a retry action instead of an empty map', async () => {
    api.listReasoningMaps.mockResolvedValue([failed]);
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue({ cost: null });
    const page = await openTab();
    expect(page.container.querySelector('[role="alert"]')?.textContent).toContain(failed.run.failure_message);
    expect(api.readReasoningMap).not.toHaveBeenCalled();
    await act(() => button('Retry mapping')?.click());
    expect(api.generateReasoningMap).toHaveBeenCalledWith({
      path: { project_id: 'P' },
      body: { revision: 3, regenerate: false },
    });
    await page.unmount();
  });

  it('reads cost without fetching draft contents during the first run', async () => {
    api.listReasoningMaps.mockResolvedValue([current]);
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue({ cost: { total_cost_usd: 0.45 } });
    const page = await openTab();
    expect(api.getWorkflowStateApiWorkflowsWorkflowRunIdGet).toHaveBeenCalledWith({
      path: { workflow_run_id: 'current' },
      query: { include_state: false, include_messages: false },
    });
    expect(page.container.querySelector('header')?.textContent).toContain('$0.45');
    expect(api.readReasoningMap).not.toHaveBeenCalled();
    await page.unmount();
  });

  it('requests a map on demand for the open revision', async () => {
    const page = await openTab();
    expect(api.generateReasoningMap).not.toHaveBeenCalled();
    await act(() => button('Generate reasoning map')?.click());
    expect(api.generateReasoningMap).toHaveBeenCalledWith({
      path: { project_id: 'P' },
      body: { revision: 3, regenerate: false },
    });
    await page.unmount();
  });

  it('disallows generation during processing and on an old revision', async () => {
    view.overview.workflow_runs[0].run.status = 'running';
    const page = await openTab();
    expect(button('Generate reasoning map')?.disabled).toBe(true);
    await page.unmount();
    view.readOnly = true;
    view.overview.workflow_runs[0].run.status = 'completed';
    const old = await openTab();
    expect(button('Generate reasoning map')).toBeUndefined();
    await old.unmount();
  });

  it('keeps the last checked map available when stopping a replacement after reload', async () => {
    api.listReasoningMaps.mockResolvedValue([current, previous]);
    const page = await openTab();
    expect(api.readReasoningMap).toHaveBeenCalledWith({
      path: { project_id: 'P', run_id: 'previous' },
      query: { revision: 3 },
    });
    const stop = button('Stop');
    await act(() => stop?.click());
    expect(api.cancelWorkflowRunEndpointApiWorkflowRunsWorkflowRunIdCancelPost).toHaveBeenCalledWith({
      path: { workflow_run_id: 'current' },
    });
    await page.unmount();
  });
});

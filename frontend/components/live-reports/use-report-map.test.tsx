import { act } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flush, renderInto, testQueryClient, withQueryClient } from '@/lib/test-render';
import { useReportMap, withMap } from './use-report-map';

const api = vi.hoisted(() => ({
  getLiveReportMap: vi.fn(),
  requestLiveReportMap: vi.fn(),
  listReasoningMaps: vi.fn(),
  readReasoningMap: vi.fn(),
  cancelWorkflowRunEndpointApiWorkflowRunsWorkflowRunIdCancelPost: vi.fn(),
}));
vi.mock('@/lib/generated-api', () => api);

const intake = { name: 'intake.md', content: 'Housing', modified_at: 't1' };
const chosen = { intake_time: 't1', revision: 2, run_id: 'A', approved: false, reused: true };
const complete = { ready: true, run: { id: 'A', status: 'completed' } };
const running = { ready: false, run: { id: 'A', status: 'running' } };
let map: ReturnType<typeof useReportMap>;
const seen = (value: ReturnType<typeof useReportMap>) => (map = value);
function Probe() {
  seen(useReportMap('project', [intake]));
  return null;
}

async function mount() {
  const view = await renderInto(withQueryClient(testQueryClient(), <Probe />));
  for (let i = 0; i < 4; i++) await flush();
  return view;
}

describe('report map selection', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.getLiveReportMap.mockResolvedValue(chosen);
    api.listReasoningMaps.mockResolvedValue([running]);
    api.readReasoningMap.mockResolvedValue({ result: { markdown: 'Map A', document_map: {} } });
  });

  it('recovers the pinned preview after reload and corrects that version even with a newer map', async () => {
    api.listReasoningMaps.mockResolvedValue([{ ...complete, run: { id: 'B', status: 'completed' } }, complete]);
    const view = await mount();
    expect(api.readReasoningMap).toHaveBeenCalledWith({
      path: { project_id: 'project', run_id: 'A' },
      query: { revision: 2 },
    });
    expect(map.files[1]).toMatchObject({ content: 'Map A', modified_at: 't1' });
    api.requestLiveReportMap.mockResolvedValue(chosen);
    await act(() => map.request({}, 'Correct C1'));
    expect(api.requestLiveReportMap).toHaveBeenCalledWith({
      path: { project_id: 'project' },
      body: { intake_time: 't1', current_id: 'A', answers: {}, correction: 'Correct C1' },
    });
    await view.unmount();
  });

  it('starts from the saved intake and stops an active workflow without reading a draft', async () => {
    api.getLiveReportMap.mockResolvedValue(null);
    const view = await mount();
    const answers = { 'Who decides?': 'Governors' };
    api.requestLiveReportMap.mockResolvedValue(chosen);
    api.getLiveReportMap.mockResolvedValue(chosen);
    await act(() => map.request(answers));
    for (let i = 0; i < 3; i++) await flush();
    expect(api.requestLiveReportMap).toHaveBeenCalledWith({
      path: { project_id: 'project' },
      body: { intake_time: 't1', answers, correction: '' },
    });
    expect(map.running).toBe(true);
    expect(api.readReasoningMap).not.toHaveBeenCalled();
    await act(() => map.stop());
    expect(api.cancelWorkflowRunEndpointApiWorkflowRunsWorkflowRunIdCancelPost).toHaveBeenCalledWith({
      path: { workflow_run_id: 'A' },
    });
    await view.unmount();
  });

  it('hides a previous plan once the intake or selection changes', () => {
    const files = [intake, { name: 'research-plan.md', content: 'Old plan' }];
    expect(withMap(files, { ...chosen, approved: true })).toEqual(files);
    expect(withMap(files, { ...chosen, approved: true, intake_time: 'older' })).toEqual([intake]);
    expect(withMap(files, chosen)).toEqual([intake]);
  });
});

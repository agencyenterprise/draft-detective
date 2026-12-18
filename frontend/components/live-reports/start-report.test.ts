import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const api = vi.hoisted(() => ({
  createProjectEndpointApiProjectsPost: vi.fn(),
  createThreadApiChatThreadsPost: vi.fn(),
  deleteProjectEndpointApiProjectProjectIdDelete: vi.fn(),
  deleteThreadApiChatThreadsThreadIdDelete: vi.fn(),
  getWorkflowStateApiWorkflowsWorkflowRunIdGet: vi.fn(),
  startMultipleWorkflowsApiWorkflowsStartMultiplePost: vi.fn(),
}));
const upload = vi.hoisted(() => ({ uploadSingleFile: vi.fn() }));

vi.mock('@/lib/generated-api', () => ({
  ...api,
  FileRole: { Main: 'main' },
  ProjectKind: { LiveReport: 'live_report' },
  WorkflowRunStatus: { Completed: 'completed', Failed: 'failed', Cancelled: 'cancelled' },
  WorkflowRunType: { DocumentProcessing: 'document_processing' },
}));
vi.mock('@/lib/hooks/upload', () => upload);

import { READ_POLL_MS, READ_TIMEOUT_MS, ReadTimeout, stalledAction, startReport, waitUntilRead } from './start-report';

const FILE = new File(['%PDF'], 'report.pdf', { type: 'application/pdf' });
const status = (value: string) => ({ run: { status: value } });

beforeEach(() => {
  vi.resetAllMocks();
  api.createProjectEndpointApiProjectsPost.mockResolvedValue({ project: { id: 'p1' } });
  api.startMultipleWorkflowsApiWorkflowsStartMultiplePost.mockResolvedValue({ workflow_run_ids: ['run1'] });
  api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue(status('completed'));
  api.createThreadApiChatThreadsPost.mockResolvedValue({ id: 't1' });
  api.deleteProjectEndpointApiProjectProjectIdDelete.mockResolvedValue(undefined);
  api.deleteThreadApiChatThreadsThreadIdDelete.mockResolvedValue(undefined);
  upload.uploadSingleFile.mockResolvedValue(undefined);
});

afterEach(() => {
  vi.useRealTimers();
});

describe('startReport', () => {
  it("uploads the report to a live report's project, reads it, then starts the live report on it", async () => {
    const stages: string[] = [];
    const id = await startReport(FILE, (stage) => stages.push(stage.label));

    expect(id).toEqual({ id: 't1', read: true });
    expect(api.createProjectEndpointApiProjectsPost).toHaveBeenCalledWith({
      body: { title: 'report.pdf', kind: 'live_report' },
    });
    expect(upload.uploadSingleFile).toHaveBeenCalledWith(
      FILE,
      expect.objectContaining({ projectId: 'p1', fileRole: 'main' }),
    );
    expect(api.startMultipleWorkflowsApiWorkflowsStartMultiplePost).toHaveBeenCalledWith({
      body: { project_id: 'p1', workflow_types: ['document_processing'] },
    });
    expect(api.createThreadApiChatThreadsPost).toHaveBeenCalledWith({
      body: { kind: 'live_report', title: 'report.pdf', project_id: 'p1' },
    });
    expect(stages).toEqual(['Uploading the report…', 'Reading the report…']);
    expect(api.deleteProjectEndpointApiProjectProjectIdDelete).not.toHaveBeenCalled();
  });

  it('creates the live report before the upload, so a start the page never finishes stays listed', async () => {
    const order: string[] = [];
    api.createThreadApiChatThreadsPost.mockImplementation(async () => (order.push('thread'), { id: 't1' }));
    upload.uploadSingleFile.mockImplementation(async () => void order.push('upload'));
    await startReport(FILE, () => {});
    expect(order).toEqual(['thread', 'upload']);
  });

  it.each([
    ['the upload fails', () => upload.uploadSingleFile.mockRejectedValue(new Error('offline'))],
    [
      'the report cannot be read',
      () => api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue(status('failed')),
    ],
  ])('deletes the live report, and its project with it, when %s', async (_, fail) => {
    fail();
    await expect(startReport(FILE, () => {})).rejects.toThrow();
    expect(api.deleteThreadApiChatThreadsThreadIdDelete).toHaveBeenCalledWith({ path: { thread_id: 't1' } });
    expect(api.deleteProjectEndpointApiProjectProjectIdDelete).not.toHaveBeenCalled();
  });

  it('deletes the project alone when the live report cannot be created', async () => {
    api.createThreadApiChatThreadsPost.mockRejectedValue(new Error('500'));
    await expect(startReport(FILE, () => {})).rejects.toThrow('500');
    expect(api.deleteProjectEndpointApiProjectProjectIdDelete).toHaveBeenCalledWith({ path: { project_id: 'p1' } });
  });

  it('keeps a live report whose report is still being read when the page stops waiting', async () => {
    vi.useFakeTimers();
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue(status('running'));

    const started = startReport(FILE, () => {});
    await vi.advanceTimersByTimeAsync(READ_TIMEOUT_MS + READ_POLL_MS * 2);

    expect(await started).toEqual({ id: 't1', read: false });
    expect(api.deleteThreadApiChatThreadsThreadIdDelete).not.toHaveBeenCalled();
    expect(api.deleteProjectEndpointApiProjectProjectIdDelete).not.toHaveBeenCalled();
  });

  it("shows the start's own error when the clean-up fails too", async () => {
    upload.uploadSingleFile.mockRejectedValue(new Error('offline'));
    api.deleteThreadApiChatThreadsThreadIdDelete.mockRejectedValue(new Error('gone'));
    await expect(startReport(FILE, () => {})).rejects.toThrow('offline');
  });
});

describe('waitUntilRead', () => {
  it('asks again until the report has been read', async () => {
    vi.useFakeTimers();
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet
      .mockResolvedValueOnce(status('pending'))
      .mockResolvedValueOnce(status('running'))
      .mockResolvedValueOnce(status('completed'));

    const read = waitUntilRead('run1', 'report.pdf');
    await vi.advanceTimersByTimeAsync(READ_POLL_MS * 2);
    await read;

    expect(api.getWorkflowStateApiWorkflowsWorkflowRunIdGet).toHaveBeenCalledTimes(3);
    expect(api.getWorkflowStateApiWorkflowsWorkflowRunIdGet).toHaveBeenCalledWith({
      path: { workflow_run_id: 'run1' },
      query: { include_state: false, include_messages: false },
    });
  });

  it('gives up on a report whose reading was stopped', async () => {
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue(status('cancelled'));
    await expect(waitUntilRead('run1', 'report.pdf')).rejects.toThrow(`"report.pdf" couldn't be read`);
  });

  it('stops waiting after the timeout', async () => {
    vi.useFakeTimers();
    api.getWorkflowStateApiWorkflowsWorkflowRunIdGet.mockResolvedValue(status('running'));

    const read = waitUntilRead('run1', 'report.pdf');
    const failed = expect(read).rejects.toBeInstanceOf(ReadTimeout);
    await vi.advanceTimersByTimeAsync(READ_TIMEOUT_MS + READ_POLL_MS * 2);
    await failed;
  });

  it('fails at once when no reading started', async () => {
    await expect(waitUntilRead(undefined, 'report.pdf')).rejects.toThrow("processing didn't start");
    expect(api.getWorkflowStateApiWorkflowsWorkflowRunIdGet).not.toHaveBeenCalled();
  });
});

describe('stalledAction', () => {
  it('waits while the report is read, starts once read, and offers to delete one with nothing to start from', () => {
    expect(stalledAction(null)).toBe('wait');
    expect(stalledAction('reading')).toBe('wait');
    expect(stalledAction('ready')).toBe('start');
    expect(stalledAction('missing')).toBe('delete');
    expect(stalledAction('failed')).toBe('delete');
  });
});

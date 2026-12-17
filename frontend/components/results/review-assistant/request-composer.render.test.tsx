import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act } from 'react';
import { toast } from 'sonner';
import {
  FileListItem,
  FileRole,
  listProjectFilesEndpointApiProjectProjectIdFilesGet,
  ProjectOverview,
  ReviewAssistantOutput,
  startReviewAssistantRequestEndpointApiProjectProjectIdReviewAssistantRequestsPost,
} from '@/lib/generated-api';
import { flush, renderInto, testQueryClient, withQueryClient, type Rendered } from '@/lib/test-render';
import { fakeTus, heldUpload, resetFakeTus } from '@/lib/hooks/upload/fake-tus';
import { RequestComposer } from './request-composer';

vi.mock('@uppy/tus', async () => ({ default: (await import('@/lib/hooks/upload/fake-tus')).FakeTus }));
vi.mock('@/lib/api', () => ({ baseUrl: 'http://api.test', getAuthHeader: async () => 'Bearer token-1' }));
vi.mock('@/lib/generated-api', async (original) => ({
  ...(await original<typeof import('@/lib/generated-api')>()),
  listProjectFilesEndpointApiProjectProjectIdFilesGet: vi.fn(),
  startReviewAssistantRequestEndpointApiProjectProjectIdReviewAssistantRequestsPost: vi.fn(),
}));
vi.mock('sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const PROJECT = 'project-1';
const listFiles = vi.mocked(listProjectFilesEndpointApiProjectProjectIdFilesGet);
const startRequest = vi.mocked(startReviewAssistantRequestEndpointApiProjectProjectIdReviewAssistantRequestsPost);
const onStarted = vi.fn();
let rendered: Rendered | undefined;

const overview = { project: { id: PROJECT, current_revision: 1 }, files: [] } as unknown as ProjectOverview;

function pdf(name: string): File {
  return new File(['x'.repeat(10)], name, { type: 'application/pdf' });
}

/** The project's file listing: one review document for each name the server now holds. */
function filesInProject(...names: string[]): FileListItem[] {
  return names.map(
    (name, i) =>
      ({
        id: `file-${name}`,
        file_name: name,
        file_size: 10,
        role: FileRole.ReviewInput,
        created_at: new Date(Date.UTC(2026, 0, 1, 0, 0, i)).toISOString(),
      }) as unknown as FileListItem,
  );
}

/** The listing before the upload, then after it. */
function projectHolds(...names: string[]): void {
  listFiles.mockResolvedValueOnce([]).mockResolvedValueOnce(filesInProject(...names));
}

function button(label: string): HTMLButtonElement | undefined {
  return [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);
}

async function act_(fn: () => void): Promise<void> {
  await act(async () => fn());
  await flush();
}

async function stage(files: File[]): Promise<void> {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
  Object.defineProperty(input, 'files', { value: files, configurable: true });
  await act_(() => input.dispatchEvent(new Event('change', { bubbles: true })));
}

async function generate(): Promise<void> {
  const target = button('Generate');
  if (!target || target.disabled) throw new Error(`Generate is not available in: ${document.body.textContent}`);
  await act_(() => target.click());
}

/** The per-file cancel button of the n-th file in the progress list. */
async function cancelFile(index: number): Promise<void> {
  await act_(() => document.querySelectorAll<HTMLButtonElement>('button[title="Cancel upload"]')[index].click());
}

/** Whether the composer is back to idle, ready for another Generate. */
const idle = () => button('Generate') !== undefined;

const lostToast = (missing: number, sent: number) =>
  `${missing} of ${sent} files did not upload, so nothing was started. Retry them or remove them, then generate again.`;

beforeEach(async () => {
  vi.clearAllMocks();
  resetFakeTus();
  startRequest.mockResolvedValue({ workflow_run_id: 'run-1' } as never);
  rendered = await renderInto(
    withQueryClient(testQueryClient(), <RequestComposer overview={overview} onStarted={onStarted} />),
  );
  await act_(() => document.querySelector<HTMLButtonElement>('button[aria-pressed]')!.click());
  await stage([pdf('a.pdf'), pdf('b.pdf')]);
});

afterEach(async () => {
  await rendered?.unmount();
});

describe('RequestComposer uploads', () => {
  it('starts the request with every uploaded file, in the order they were added', async () => {
    projectHolds('b.pdf', 'a.pdf');
    await generate();

    await act_(() => heldUpload('b.pdf').succeed());
    await act_(() => heldUpload('a.pdf').succeed());

    expect(startRequest).toHaveBeenCalledWith({
      path: { project_id: PROJECT },
      body: { outputs: [ReviewAssistantOutput.RevisionPlanningSummary], file_ids: ['file-a.pdf', 'file-b.pdf'] },
    });
    expect(onStarted).toHaveBeenCalledWith('run-1');
  });

  it('starts nothing when a file failed, and keeps the one that uploaded so a retry sends only the other', async () => {
    projectHolds('a.pdf');
    await generate();

    await act_(() => heldUpload('a.pdf').succeed());
    await act_(() => heldUpload('b.pdf').fail(new Error('Server said no')));

    expect(startRequest).not.toHaveBeenCalled();
    expect(toast.error).toHaveBeenCalledWith(lostToast(1, 2));
    expect(idle()).toBe(true);

    resetFakeTus();
    projectHolds('b.pdf');
    await generate();
    expect(fakeTus.held.map((h) => h.name)).toEqual(['b.pdf']);
    await act_(() => heldUpload('b.pdf').succeed());
    expect(startRequest).toHaveBeenCalledWith(
      expect.objectContaining({ body: expect.objectContaining({ file_ids: ['file-b.pdf', 'file-a.pdf'] }) }),
    );
  });

  it('holds the same way when a file was cancelled and the rest uploaded', async () => {
    projectHolds('b.pdf');
    await generate();

    await cancelFile(0);
    await act_(() => heldUpload('b.pdf').succeed());

    expect(startRequest).not.toHaveBeenCalled();
    expect(toast.error).toHaveBeenCalledWith(lostToast(1, 2));
    expect(idle()).toBe(true);
  });

  it('goes back to idle, without the partial-upload message, when every file failed or was cancelled', async () => {
    listFiles.mockResolvedValueOnce([]);
    await generate();

    await act_(() => heldUpload('a.pdf').fail(new Error('Server said no')));
    expect(idle()).toBe(false);
    await cancelFile(0);

    expect(idle()).toBe(true);
    expect(startRequest).not.toHaveBeenCalled();
    expect(toast.error).not.toHaveBeenCalledWith(lostToast(2, 2));
    expect(listFiles).toHaveBeenCalledOnce();
  });

  it('on Cancel all, keeps the files that already uploaded and starts nothing', async () => {
    projectHolds('a.pdf');
    await generate();
    await act_(() => heldUpload('a.pdf').succeed());

    await act_(() => button('Cancel All')!.click());

    expect(idle()).toBe(true);
    expect(startRequest).not.toHaveBeenCalled();
    expect(toast.error).not.toHaveBeenCalledWith(lostToast(1, 2));

    resetFakeTus();
    projectHolds('b.pdf');
    await generate();
    expect(fakeTus.held.map((h) => h.name)).toEqual(['b.pdf']);
  });
});

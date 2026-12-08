import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act } from 'react';
import { toast } from 'sonner';
import { ApiError } from '@/lib/api-error';
import { saveFileResponse } from '@/lib/file-download';
import {
  downloadAllLogsApiAdminLogsDownloadAllGet,
  downloadLogDayApiAdminLogsDownloadDayDayGet,
  listLogsApiAdminLogsGet,
} from '@/lib/generated-api';
import { flush, renderInto, Rendered, testQueryClient, withQueryClient } from '@/lib/test-render';
import { LogsList } from './logs-list';

vi.mock('@/lib/generated-api', async (original) => ({
  ...(await original<typeof import('@/lib/generated-api')>()),
  listLogsApiAdminLogsGet: vi.fn(),
  downloadLogDayApiAdminLogsDownloadDayDayGet: vi.fn(),
  downloadAllLogsApiAdminLogsDownloadAllGet: vi.fn(),
}));
vi.mock('@/lib/file-download', () => ({ saveFileResponse: vi.fn() }));
vi.mock('sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

let rendered: Rendered;

beforeEach(async () => {
  vi.mocked(listLogsApiAdminLogsGet).mockResolvedValue([
    { date: '2026-11-25', file_count: 16, size_bytes: 10, modified_at: new Date('2026-11-25T10:00:00Z') },
    { date: '2026-11-24', file_count: 40, size_bytes: 20, modified_at: new Date('2026-11-24T10:00:00Z') },
  ]);
  rendered = await renderInto(withQueryClient(testQueryClient(), <LogsList />));
  await flush();
});
afterEach(async () => {
  await rendered.unmount();
  vi.clearAllMocks();
});

/** The download button in the row of `day`. */
function downloadButton(day: string): HTMLButtonElement {
  const row = [...rendered.container.querySelectorAll('tr')].find((r) => r.textContent?.includes(day));
  const button = row?.querySelector('button');
  if (!button) throw new Error(`no download button for ${day}`);
  return button;
}

type DayDownload = Awaited<ReturnType<typeof downloadLogDayApiAdminLogsDownloadDayDayGet>>;

describe('LogsList download', () => {
  it('saves the zip of the day that was clicked', async () => {
    const file = { data: new Blob(['zip']), response: new Response() };
    vi.mocked(downloadLogDayApiAdminLogsDownloadDayDayGet).mockResolvedValue(file as unknown as DayDownload);

    await act(async () => downloadButton('2026-11-24').click());
    await flush();

    expect(downloadLogDayApiAdminLogsDownloadDayDayGet).toHaveBeenCalledWith({
      path: { day: '2026-11-24' },
      responseStyle: 'fields',
    });
    expect(saveFileResponse).toHaveBeenCalledWith(file, 'logs-2026-11-24.zip');
  });

  it('disables only the row being downloaded, until it finishes', async () => {
    let finish!: (file: DayDownload) => void;
    vi.mocked(downloadLogDayApiAdminLogsDownloadDayDayGet).mockReturnValue(
      new Promise((resolve) => (finish = resolve)) as ReturnType<typeof downloadLogDayApiAdminLogsDownloadDayDayGet>,
    );

    await act(async () => downloadButton('2026-11-25').click());
    await flush();
    expect(downloadButton('2026-11-25').disabled).toBe(true);
    expect(downloadButton('2026-11-24').disabled).toBe(false);

    await act(async () => finish({ data: new Blob(['zip']), response: new Response() } as unknown as DayDownload));
    await flush();
    expect(downloadButton('2026-11-25').disabled).toBe(false);
  });

  it("shows the server's reason when the download is refused", async () => {
    vi.mocked(downloadLogDayApiAdminLogsDownloadDayDayGet).mockRejectedValue(
      new ApiError(404, 'No log files for that day'),
    );

    await act(async () => downloadButton('2026-11-25').click());
    await flush();

    expect(saveFileResponse).not.toHaveBeenCalled();
    expect(toast.error).toHaveBeenCalledWith('No log files for that day');
    expect(downloadButton('2026-11-25').disabled).toBe(false);
  });
});

/** The "Download all" button above the table. */
function downloadAllButton(): HTMLButtonElement {
  const button = [...rendered.container.querySelectorAll('button')].find((b) =>
    b.textContent?.includes('Download all'),
  );
  if (!button) throw new Error('no Download all button');
  return button;
}

describe('LogsList download all', () => {
  it('saves the zip the server sends, with its headers', async () => {
    const file = { data: new Blob(['zip']), response: new Response() };
    vi.mocked(downloadAllLogsApiAdminLogsDownloadAllGet).mockResolvedValue(
      file as unknown as Awaited<ReturnType<typeof downloadAllLogsApiAdminLogsDownloadAllGet>>,
    );

    await act(async () => downloadAllButton().click());
    await flush();

    expect(downloadAllLogsApiAdminLogsDownloadAllGet).toHaveBeenCalledWith({ responseStyle: 'fields' });
    expect(saveFileResponse).toHaveBeenCalledWith(file, 'logs.zip');
  });

  it('is disabled when there are no log files', async () => {
    await rendered.unmount();
    vi.mocked(listLogsApiAdminLogsGet).mockResolvedValue([]);
    rendered = await renderInto(withQueryClient(testQueryClient(), <LogsList />));
    await flush();

    expect(downloadAllButton().disabled).toBe(true);
  });
});

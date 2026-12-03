import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { flush, renderInto, type Rendered } from '@/lib/test-render';
import { WorkflowConfigDialog } from './workflow-config-dialog';

const mocks = vi.hoisted(() => {
  const content = vi.fn();
  return {
    content,
    toastError: vi.fn(),
    contentModule: () => ({
      WorkflowConfigDialog: (props: { isOpen: boolean }) => {
        content(props);
        return null;
      },
    }),
  };
});

vi.mock('./workflow-config-dialog-content', () => mocks.contentModule());
vi.mock('sonner', () => ({ toast: { error: mocks.toastError } }));

let rendered: Rendered | undefined;
afterEach(async () => {
  await rendered?.unmount();
  rendered = undefined;
  vi.clearAllMocks();
  vi.doMock('./workflow-config-dialog-content', () => mocks.contentModule());
});

const onCancel = vi.fn();

/** The dynamic import resolves over a few ticks. */
async function settle() {
  for (let tick = 0; tick < 5; tick++) await flush();
}

function dialog(isOpen: boolean, Subject = WorkflowConfigDialog) {
  return <Subject isOpen={isOpen} projectId="project-1" onConfirm={() => {}} onCancel={onCancel} />;
}

describe('WorkflowConfigDialog', () => {
  it('does not mount the dialog while it has never been opened', async () => {
    rendered = await renderInto(dialog(false));
    await settle();
    await rendered.rerender(dialog(false));
    await settle();

    expect(mocks.content).not.toHaveBeenCalled();
  });

  it('loads the dialog when it opens, and keeps it mounted once closed', async () => {
    rendered = await renderInto(dialog(false));
    await rendered.rerender(dialog(true));
    await settle();
    expect(mocks.content).toHaveBeenLastCalledWith(expect.objectContaining({ isOpen: true, projectId: 'project-1' }));

    await rendered.rerender(dialog(false));
    await settle();
    expect(mocks.content).toHaveBeenLastCalledWith(expect.objectContaining({ isOpen: false }));
  });

  it('starts loading the dialog once the browser is idle, without opening it', async () => {
    const imported = vi.fn();
    vi.doMock('./workflow-config-dialog-content', () => {
      imported();
      return mocks.contentModule();
    });
    vi.resetModules();
    const { WorkflowConfigDialog: Fresh } = await import('./workflow-config-dialog');
    vi.useFakeTimers();

    try {
      rendered = await renderInto(dialog(false, Fresh));
      expect(imported).not.toHaveBeenCalled();

      await act(async () => vi.runAllTimersAsync());
    } finally {
      vi.useRealTimers();
    }
    await settle();
    expect(imported).toHaveBeenCalledOnce();
    expect(mocks.content).not.toHaveBeenCalled();
  });

  it('waits for the page to finish loading before starting the idle preload', async () => {
    const imported = vi.fn();
    vi.doMock('./workflow-config-dialog-content', () => {
      imported();
      return mocks.contentModule();
    });
    vi.resetModules();
    const { WorkflowConfigDialog: Fresh } = await import('./workflow-config-dialog');
    const readyState = vi.spyOn(document, 'readyState', 'get').mockReturnValue('interactive');
    vi.useFakeTimers();

    try {
      rendered = await renderInto(dialog(false, Fresh));
      await act(async () => vi.runAllTimersAsync());
      expect(imported).not.toHaveBeenCalled();

      readyState.mockReturnValue('complete');
      window.dispatchEvent(new Event('load'));
      await act(async () => vi.runAllTimersAsync());
    } finally {
      vi.useRealTimers();
      readyState.mockRestore();
    }
    await settle();
    expect(imported).toHaveBeenCalledOnce();
  });

  it('closes and says so when the dialog cannot be loaded', async () => {
    // A fresh copy of both modules, so neither the import nor its cache is shared.
    vi.doMock('./workflow-config-dialog-content', () => {
      throw new Error('chunk failed');
    });
    vi.resetModules();
    const { WorkflowConfigDialog: Fresh } = await import('./workflow-config-dialog');

    rendered = await renderInto(dialog(true, Fresh));
    // Callers pass a fresh onCancel each render: a re-render while the import
    // is pending must not report the failure twice.
    await rendered.rerender(dialog(true, Fresh));
    await settle();

    expect(mocks.toastError).toHaveBeenCalledOnce();
    expect(onCancel).toHaveBeenCalledOnce();
  });

  it('tries the import again on the next open after a failed one', async () => {
    let failing = true;
    vi.doMock('./workflow-config-dialog-content', () => {
      if (failing) throw new Error('chunk failed');
      return mocks.contentModule();
    });
    vi.resetModules();
    const { WorkflowConfigDialog: Fresh } = await import('./workflow-config-dialog');

    rendered = await renderInto(dialog(true, Fresh));
    await settle();
    await rendered.rerender(dialog(false, Fresh));
    failing = false;
    await rendered.rerender(dialog(true, Fresh));
    await settle();

    expect(mocks.content).toHaveBeenLastCalledWith(expect.objectContaining({ isOpen: true }));
  });
});

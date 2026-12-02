import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderInto, type Rendered } from '@/lib/test-render';

const loaded = vi.hoisted(() => ({ ok: true }));

// When its import fails, next/dynamic's component throws the error during render, as
// React.lazy does. This stand-in does the same, so the test needs no real chunk.
vi.mock('next/dynamic', () => ({
  default: () =>
    function LazyStandIn() {
      if (!loaded.ok) throw new Error('Failed to load chunk');
      return <div data-testid="thread">thread</div>;
    },
}));

let view: Rendered | undefined;

beforeEach(() => {
  // React reports caught render errors on the console; that output is expected here.
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
});

afterEach(async () => {
  await view?.unmount();
  view = undefined;
  vi.restoreAllMocks();
});

async function renderTranscript(threadLoads: boolean) {
  loaded.ok = threadLoads;
  const { AgentTranscript } = await import('./agent-transcript');
  view = await renderInto(
    <div>
      <p data-testid="sibling">Results</p>
      <AgentTranscript messages={[]} />
    </div>,
  );
  return view.container;
}

describe('AgentTranscript', () => {
  it('renders the thread once its module loads', async () => {
    const container = await renderTranscript(true);
    expect(container.querySelector('[data-testid="thread"]')).not.toBeNull();
  });

  it('keeps a failed load inside the transcript, leaving the page around it rendered', async () => {
    const container = await renderTranscript(false);
    expect(container.querySelector('[data-testid="sibling"]')).not.toBeNull();
    expect(container.querySelector('[role="alert"]')).not.toBeNull();
  });
});

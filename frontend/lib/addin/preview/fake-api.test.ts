import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DEFAULT_SCENARIO, type PreviewScenario } from './scenario';
import { textEvents } from './fake-conversation';

const WORD = 'http://api.test/api/microsoft/word';
const realFetch = window.fetch;

/** A fresh stand-in: it installs once per page load, so each test loads its own module. */
async function install(scenario: Partial<PreviewScenario> = {}) {
  vi.resetModules();
  const { installFakeApi } = await import('./fake-api');
  installFakeApi({ ...DEFAULT_SCENARIO, ...scenario });
}

function send(message: string, { signal, threadId }: { signal?: AbortSignal; threadId?: string } = {}) {
  const form = new FormData();
  form.append('url', '');
  form.append('message', message);
  if (threadId) form.append('thread_id', threadId);
  return fetch(`${WORD}/chat/thread/stream`, { method: 'POST', body: form, signal });
}

type History = { thread_id: string | null; messages: { type: string }[]; pending_suggestion_id: string | null };
const history = async (threadId?: string) =>
  (await (await fetch(`${WORD}/chat/thread${threadId ? `?thread_id=${threadId}` : ''}`)).json()) as History;

beforeEach(() => vi.useRealTimers());
afterEach(() => {
  window.fetch = realFetch;
});

describe('the preview stand-in API', () => {
  it('stores an answer only once all of it was sent', async () => {
    await install();
    await (await send('What does this conclude?')).text();

    expect((await history()).messages.map((m) => m.type)).toEqual(['human', 'ai']);
  });

  it('stops an answer when the pane stops it, and keeps only the question', async () => {
    await install();
    const stop = new AbortController();
    const response = await send('What does this conclude?', { signal: stop.signal });
    stop.abort();

    await expect(response.text()).rejects.toThrow();
    expect((await history()).messages.map((m) => m.type)).toEqual(['human']);
  });

  it('refuses to carry an answer on without a key, and the card still waits', async () => {
    await install({ chat: 'card', key: false });
    const shown = await history();
    const resumed = await fetch(`${WORD}/chat/thread/resume`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: '', thread_id: shown.thread_id }),
    });

    expect(resumed.status).toBe(403);
    expect((await history()).pending_suggestion_id).toBe('card-1');
  });
});

describe('conversations in the preview', () => {
  type Listed = { id: string; title: string | null }[];
  const listed = async () => (await (await fetch(`${WORD}/chat/threads`)).json()) as Listed;

  it('answers each message in the conversation it names, and starts one when it names none', async () => {
    await install({ chat: 'empty' });
    const first = await send('What does this conclude?');
    await first.text();
    const firstId = first.headers.get('X-Thread-Id')!;
    await (await send('Another question')).text();
    await (await send('Back to the first', { threadId: firstId })).text();

    expect((await listed()).map((t) => t.title)).toEqual(['What does this conclude?', 'Another question']);
    expect((await history(firstId)).messages.map((m) => m.type)).toEqual(['human', 'ai', 'human', 'ai']);
    // Opened afresh, the pane shows the one with the most recent message.
    expect((await history()).thread_id).toBe(firstId);
    expect((await send('Nowhere', { threadId: 'nothing' })).status).toBe(404);
    // Three answers paced like typing.
  }, 15_000);
});

describe('textEvents', () => {
  it('streams the text so it joins back exactly, blank lines and all', () => {
    const text = 'A heading\n\n- one;\n- two.\n\n  Indented *and* done.';
    expect(
      textEvents(text)
        .map((event) => ('v' in event ? event.v : ''))
        .join(''),
    ).toBe(text);
  });
});

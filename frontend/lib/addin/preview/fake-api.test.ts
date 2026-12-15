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

function send(message: string, signal?: AbortSignal) {
  const form = new FormData();
  form.append('url', '');
  form.append('message', message);
  return fetch(`${WORD}/chat/thread/stream`, { method: 'POST', body: form, signal });
}

const history = async () => (await (await fetch(`${WORD}/chat/thread`)).json()) as { messages: { type: string }[] };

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
    const response = await send('What does this conclude?', stop.signal);
    stop.abort();

    await expect(response.text()).rejects.toThrow();
    expect((await history()).messages.map((m) => m.type)).toEqual(['human']);
  });

  it('refuses to carry an answer on without a key, and the card still waits', async () => {
    await install({ chat: 'card', key: false });
    const resumed = await fetch(`${WORD}/chat/thread/resume`, { method: 'POST' });

    expect(resumed.status).toBe(403);
    const after = (await (await fetch(`${WORD}/chat/thread`)).json()) as { pending_suggestion_id: string | null };
    expect(after.pending_suggestion_id).toBe('card-1');
  });
});

describe('past conversations in the preview', () => {
  type Listed = { id: string; title: string | null; current: boolean }[];
  const listed = async () => (await (await fetch(`${WORD}/chat/threads`)).json()) as Listed;
  // As the generated client sends it: a Request with a JSON body.
  const open = (id: string) =>
    fetch(
      new Request(`${WORD}/chat/thread/open`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: '', thread_id: id }),
      }),
    );

  it('keeps a conversation set aside by New chat, and brings it back when reopened', async () => {
    await install({ chat: 'empty' });
    await (await send('What does this conclude?')).text();
    const [first] = await listed();
    await fetch(`${WORD}/chat/thread/clear`, { method: 'POST' });
    await (await send('Another question')).text();

    expect((await listed()).map((t) => [t.title, t.current])).toEqual([
      ['Another question', true],
      ['What does this conclude?', false],
    ]);
    expect((await open(first.id)).status).toBe(204);
    expect((await history()).messages.map((m) => m.type)).toEqual(['human', 'ai']);
    expect((await listed()).find((t) => t.current)?.id).toBe(first.id);
    // Reopening the current one changes nothing, as on the real route.
    expect((await open(first.id)).status).toBe(204);
    expect((await open('nothing')).status).toBe(404);
  });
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

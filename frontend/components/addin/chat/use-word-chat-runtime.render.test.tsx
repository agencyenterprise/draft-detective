import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, useLayoutEffect } from 'react';
import { ApiError } from '@/lib/api-error';
import { documentFile, selectedText } from '@/lib/addin/pane-document';
import { streamWordChatResume, streamWordChatTurn } from '@/lib/addin/word-chat-stream';
import type { ChatStreamEvent } from '@/lib/chat/stream';
import { getThreadApiMicrosoftWordChatThreadGet, type WordChatHistory } from '@/lib/generated-api';
import { flush, renderInto, Rendered, testQueryClient, withQueryClient } from '@/lib/test-render';
import { useWordChatRuntime } from './use-word-chat-runtime';

vi.mock('@/lib/generated-api', async (original) => ({
  ...(await original<typeof import('@/lib/generated-api')>()),
  getThreadApiMicrosoftWordChatThreadGet: vi.fn(),
}));
// Two versions of the document, told apart by identity.
const V1 = new Blob(['v1']);
const V2 = new Blob(['v2']);
const VERSIONS = new Map([
  [V1, 'v1'],
  [V2, 'v2'],
]);

vi.mock('@/lib/addin/pane-document', () => ({
  documentFile: vi.fn(),
  selectedText: vi.fn(),
  fingerprint: async (file: Blob) => `fp:${VERSIONS.get(file)}`,
}));
vi.mock('@/lib/addin/word-chat-stream', async (original) => ({
  ...(await original<typeof import('@/lib/addin/word-chat-stream')>()),
  streamWordChatTurn: vi.fn(),
  streamWordChatResume: vi.fn(),
}));

const history = vi.mocked(getThreadApiMicrosoftWordChatThreadGet);
const file = vi.mocked(documentFile);
const selection = vi.mocked(selectedText);
const stream = vi.mocked(streamWordChatTurn);
const resumeStream = vi.mocked(streamWordChatResume);

const URL = 'https://contoso.sharepoint.com/Draft.docx';
const expire = vi.fn();
const session = { email: 'ana@contoso.com', authorize: async () => 'Bearer tok', expire };

type Harness = ReturnType<typeof useWordChatRuntime>;
const seen: { current?: Harness } = {};
let rendered: Rendered | null = null;
let client = testQueryClient();

// What the pane reads as the document's key when a message is sent.
let keyNow = URL;

/**
 * The backend's conversations: the latest, which a pane opened afresh reads, and the
 * id a message naming none starts. A conversation named is read back as itself.
 */
let latest: WordChatHistory = { thread_id: null, messages: [] };
let started = 't-1';
const conversations = new Map<string, WordChatHistory>();

function Probe({ seenRef, documentUrl = URL }: { seenRef: { current?: Harness }; documentUrl?: string }) {
  const runtime = useWordChatRuntime(session, documentUrl, () => keyNow);
  useLayoutEffect(() => {
    seenRef.current = runtime;
  });
  return null;
}

async function* answer(): AsyncGenerator<ChatStreamEvent> {
  yield { t: 'message', id: 'ai-1' };
  yield { t: 'text', v: 'Done.' };
  yield { t: 'message_end', id: 'ai-1' };
}

/** A turn as the backend runs it: in the conversation named, or a new one, named as it starts. */
function served(options: Parameters<typeof streamWordChatTurn>[0]): AsyncGenerator<ChatStreamEvent> {
  options.onThread?.(options.threadId ?? started);
  return answer();
}

async function send(text: string): Promise<void> {
  await act(async () => {
    seen.current!.runtime.thread.append({ role: 'user', content: [{ type: 'text', text }] });
  });
  await flush();
  await flush();
}

async function mount(): Promise<void> {
  await rendered?.unmount();
  client = testQueryClient();
  rendered = await renderInto(withQueryClient(client, <Probe seenRef={seen} />));
  await flush();
}

/** What was sent as the document with each message: its version, or undefined. */
const sentDocuments = () =>
  stream.mock.calls.map(([options]) => (options.document ? VERSIONS.get(options.document) : undefined));
const sentTo = () => stream.mock.calls.map(([options]) => options.threadId);
const shownIds = () => seen.current!.runtime.thread.getState().messages.map((m) => m.id);

beforeEach(async () => {
  latest = { thread_id: null, messages: [] };
  started = 't-1';
  conversations.clear();
  history.mockImplementation((async ({ query }: { query: { thread_id?: string | null } }) => {
    if (!query.thread_id) return latest;
    const found = conversations.get(query.thread_id);
    if (found) return found;
    if (query.thread_id === 'gone') throw new ApiError(404, 'No conversation with that id');
    return { thread_id: query.thread_id, messages: [] };
  }) as never);
  file.mockResolvedValue(V1);
  selection.mockResolvedValue('');
  stream.mockImplementation(served);
  await mount();
});

afterEach(async () => {
  await rendered?.unmount();
  rendered = null;
  seen.current = undefined;
  vi.resetAllMocks();
});

describe('useWordChatRuntime', () => {
  it('opened afresh, shows the conversation with the most recent message, and sends to it', async () => {
    latest = { thread_id: 't-latest', messages: [{ id: 'h-old', type: 'human', content: 'Earlier' }] };
    await mount();

    expect(history.mock.calls[0][0]).toMatchObject({ query: { url: URL } });
    expect(shownIds()).toEqual(['h-old']);
    await send('more');
    expect(sentTo()).toEqual(['t-latest']);
  });

  it('a first message starts a conversation, and the next ones go to it', async () => {
    await send('first');
    await send('second');

    expect(sentTo()).toEqual([null, 't-1']);
    expect(seen.current!.threadId).toBe('t-1');
  });

  it('goes on in the conversation a first message started even when reading it back failed', async () => {
    history.mockImplementationOnce(async () => {
      throw new ApiError(503, 'down');
    });
    await send('first');
    await send('second');

    expect(sentTo()).toEqual([null, 't-1']);
    // The first exchange stays on screen, the second's stored copy under it.
    expect(sentDocuments()).toEqual(['v1', undefined]);
  });

  it('keeps the conversation it opened on when reading it back after a turn failed', async () => {
    latest = { thread_id: 't-latest', messages: [{ id: 'h-old', type: 'human', content: 'Earlier' }] };
    await mount();
    history.mockImplementationOnce(async () => {
      throw new ApiError(503, 'down');
    });
    await send('more');

    expect(shownIds()[0]).toBe('h-old');
    expect(shownIds().length).toBeGreaterThan(1);
  });

  it('reopening the conversation it shows sends the document again: another pane may have sent another copy', async () => {
    await send('first');
    await act(async () => seen.current!.open.mutate('t-1'));
    await flush();
    await send('second');

    expect(sentTo()).toEqual([null, 't-1']);
    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('keeps its conversation whatever another pane writes to', async () => {
    await send('first');
    // Another pane on the same document now has the most recent message elsewhere.
    latest = { thread_id: 't-other', messages: [] };
    await send('second');

    expect(sentTo()).toEqual([null, 't-1']);
  });

  it('sends the document with the first message, and again only once it changed', async () => {
    await send('first');
    await send('second');
    file.mockResolvedValue(V2);
    await send('third');

    expect(sentDocuments()).toEqual(['v1', undefined, 'v2']);
    expect(stream.mock.calls[0][0]).toMatchObject({ url: URL, message: 'first', authorization: 'Bearer tok' });
  });

  it('sends the selection along with the message', async () => {
    selection.mockResolvedValue('the only option');
    await send('Is this right?');

    expect(stream.mock.calls[0][0].selection).toBe('the only option');
  });

  it('New chat shows an empty conversation that its first message starts, with the document', async () => {
    await send('first');
    act(() => seen.current!.newChat());
    await flush();

    expect(shownIds()).toEqual([]);
    started = 't-2';
    await send('again');

    expect(sentTo()).toEqual([null, null]);
    expect(sentDocuments()).toEqual(['v1', 'v1']);
    expect(seen.current!.threadId).toBe('t-2');
  });

  it('opening a past conversation shows it, and its next message goes there with the document', async () => {
    await send('first');
    conversations.set('past-1', {
      thread_id: 'past-1',
      messages: [{ id: 'h-past', type: 'human', content: 'Earlier question' }],
    });
    await act(async () => seen.current!.open.mutate('past-1'));
    await flush();
    await flush();
    await send('again');

    expect(history).toHaveBeenCalledWith(expect.objectContaining({ query: { url: URL, thread_id: 'past-1' } }));
    expect(shownIds()[0]).toBe('h-past');
    expect(sentTo()).toEqual([null, 'past-1']);
    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('a conversation that could not be opened leaves the one shown as it was', async () => {
    await send('first');
    const shown = shownIds();
    await act(async () => seen.current!.open.mutate('gone'));
    await flush();
    await send('again');

    expect(seen.current!.open.isError).toBe(true);
    expect(shownIds().slice(0, shown.length)).toEqual(shown);
    expect(sentTo()).toEqual([null, 't-1']);
    expect(sentDocuments()).toEqual(['v1', undefined]);
  });

  it('a turn that never started does not count the document as sent', async () => {
    await act(async () => seen.current!.open.mutate('past-1'));
    await flush();
    stream.mockImplementationOnce(() => {
      throw new ApiError(500, 'down');
    });
    await send('first');
    await send('again');

    expect(sentTo()).toEqual(['past-1', 'past-1']);
    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('sends the document again when the conversation turns out not to have it', async () => {
    await send('first');
    stream.mockImplementationOnce(() => {
      throw new ApiError(409, 'send the document');
    });
    await send('second');

    expect(sentDocuments()).toEqual(['v1', undefined, 'v1']);
    expect(stream.mock.calls[2][0]).toMatchObject({ message: 'second', threadId: 't-1' });
  });

  it('a refused sign-in sends the pane back to sign in', async () => {
    stream.mockImplementationOnce(() => {
      throw new ApiError(401);
    });
    await send('first');

    expect(expire).toHaveBeenCalled();
  });

  it('outside Word it still sends the message, without a document', async () => {
    file.mockRejectedValue(new Error('Word is not defined'));
    await send('hello');

    expect(sentDocuments()).toEqual([undefined]);
  });

  it('inside Word a failed read stops the message rather than send it without the document', async () => {
    vi.stubGlobal('Office', { context: { document: {} } });
    try {
      file.mockRejectedValue(new Error('the file is busy'));
      await send('hello');

      // Sent without it, the agent would answer from an older copy.
      expect(stream).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('sends to the document as it is now named, in a new conversation with the document', async () => {
    await send('first');
    keyNow = 'https://contoso.sharepoint.com/Saved as.docx';
    try {
      await send('after Save As');
    } finally {
      keyNow = URL;
    }

    expect(stream.mock.calls.map(([options]) => options.url)).toEqual([
      URL,
      'https://contoso.sharepoint.com/Saved as.docx',
    ]);
    // Another key is another document to the backend: its conversations are not this one.
    expect(sentTo()).toEqual([null, null]);
    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('sends the document again when the pane learned the new name before the message', async () => {
    // Opening the list reads the key too, so the pane may already be on the new name.
    await send('first');
    const saved = 'https://contoso.sharepoint.com/Saved as.docx';
    keyNow = saved;
    try {
      await rendered!.rerender(withQueryClient(client, <Probe seenRef={seen} documentUrl={saved} />));
      await flush();
      await send('after Save As');
    } finally {
      keyNow = URL;
    }

    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('names the card a paused answer waits on, and carries that conversation on through resume', async () => {
    latest = { thread_id: 't', messages: [], pending_suggestion_id: 'card-1' };
    await mount();

    expect(seen.current!.pendingSuggestionId).toBe('card-1');

    conversations.set('t', { thread_id: 't', messages: [], pending_suggestion_id: null });
    resumeStream.mockImplementation(() => answer());
    await act(async () => seen.current!.resume());
    await flush();

    expect(resumeStream).toHaveBeenCalledWith(
      expect.objectContaining({ url: URL, threadId: 't', authorization: 'Bearer tok' }),
    );
    expect(stream).not.toHaveBeenCalled();
    expect(seen.current!.pendingSuggestionId).toBeNull();
  });
});

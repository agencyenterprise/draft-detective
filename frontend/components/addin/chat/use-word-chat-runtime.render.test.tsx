import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, useLayoutEffect } from 'react';
import { ApiError } from '@/lib/api-error';
import { documentFile, selectedText } from '@/lib/addin/pane-document';
import { streamWordChatResume, streamWordChatTurn } from '@/lib/addin/word-chat-stream';
import type { ChatStreamEvent } from '@/lib/chat/stream';
import {
  clearThreadApiMicrosoftWordChatThreadClearPost,
  getThreadApiMicrosoftWordChatThreadGet,
  openThreadApiMicrosoftWordChatThreadOpenPost,
} from '@/lib/generated-api';
import { flush, renderInto, Rendered, testQueryClient, withQueryClient } from '@/lib/test-render';
import { useWordChatRuntime } from './use-word-chat-runtime';

vi.mock('@/lib/generated-api', async (original) => ({
  ...(await original<typeof import('@/lib/generated-api')>()),
  getThreadApiMicrosoftWordChatThreadGet: vi.fn(),
  clearThreadApiMicrosoftWordChatThreadClearPost: vi.fn(),
  openThreadApiMicrosoftWordChatThreadOpenPost: vi.fn(),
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
const clearThread = vi.mocked(clearThreadApiMicrosoftWordChatThreadClearPost);
const openThread = vi.mocked(openThreadApiMicrosoftWordChatThreadOpenPost);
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

async function send(text: string): Promise<void> {
  await act(async () => {
    seen.current!.runtime.thread.append({ role: 'user', content: [{ type: 'text', text }] });
  });
  await flush();
  await flush();
}

/** What was sent as the document with each message: its version, or undefined. */
const sentDocuments = () =>
  stream.mock.calls.map(([options]) => (options.document ? VERSIONS.get(options.document) : undefined));

beforeEach(async () => {
  history.mockResolvedValue({ thread_id: null, messages: [] });
  clearThread.mockResolvedValue(undefined as never);
  openThread.mockResolvedValue(undefined as never);
  file.mockResolvedValue(V1);
  selection.mockResolvedValue('');
  stream.mockImplementation(() => answer());
  client = testQueryClient();
  rendered = await renderInto(withQueryClient(client, <Probe seenRef={seen} />));
  await flush();
});

afterEach(async () => {
  await rendered?.unmount();
  rendered = null;
  seen.current = undefined;
  vi.resetAllMocks();
});

describe('useWordChatRuntime', () => {
  it('sends the document with the first message, and again only once it changed', async () => {
    await send('first');
    await send('second');
    file.mockResolvedValue(V2);
    await send('third');

    expect(sentDocuments()).toEqual(['v1', undefined, 'v2']);
    expect(stream.mock.calls[0][0]).toMatchObject({ url: URL, message: 'first', authorization: 'Bearer tok' });
  });

  it('names the conversation it shows, so a message cannot land in another one unnoticed', async () => {
    history.mockResolvedValue({ thread_id: 't-1', messages: [] });
    await send('first');
    await send('second');

    // The first was sent before the pane knew of one; the stored copy came back with it.
    expect(stream.mock.calls.map(([options]) => options.threadId)).toEqual([null, 't-1']);
  });

  it('sends the selection along with the message', async () => {
    selection.mockResolvedValue('the only option');
    await send('Is this right?');

    expect(stream.mock.calls[0][0].selection).toBe('the only option');
  });

  it('after clearing, the new conversation gets the document again', async () => {
    await send('first');
    await act(async () => seen.current!.clear.mutate());
    await flush();
    await send('again');

    expect(clearThread).toHaveBeenCalledWith({ body: { url: URL }, headers: { Authorization: 'Bearer tok' } });
    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('reopening a past conversation shows it, and its next message gets the document again', async () => {
    await send('first');
    const past = [{ id: 'h-past', type: 'human', content: 'Earlier question' }];
    history.mockResolvedValue({ thread_id: 'past-1', messages: past });
    await act(async () => seen.current!.open.mutate('past-1'));
    await flush();
    await flush();
    await send('again');

    expect(openThread).toHaveBeenCalledWith({
      body: { url: URL, thread_id: 'past-1' },
      headers: { Authorization: 'Bearer tok' },
    });
    expect(seen.current!.runtime.thread.getState().messages[0].id).toBe('h-past');
    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('a conversation that could not be reopened leaves the current one as it was', async () => {
    await send('first');
    const shown = seen.current!.runtime.thread.getState().messages.map((m) => m.id);
    openThread.mockRejectedValue(new ApiError(404, 'No conversation with that id'));
    await act(async () => seen.current!.open.mutate('gone'));
    await flush();
    await send('again');

    expect(seen.current!.open.isError).toBe(true);
    expect(
      seen
        .current!.runtime.thread.getState()
        .messages.slice(0, shown.length)
        .map((m) => m.id),
    ).toEqual(shown);
    expect(sentDocuments()).toEqual(['v1', undefined]);
  });

  it('a turn that never started does not count the document as sent', async () => {
    stream.mockImplementationOnce(() => {
      throw new ApiError(500, 'down');
    });
    await send('first');
    await send('again');

    expect(sentDocuments()).toEqual(['v1', 'v1']);
  });

  it('sends the document again when the conversation turns out not to have it', async () => {
    // Sent once; then the server's conversation changed (saved, cleared elsewhere).
    await send('first');
    stream.mockImplementationOnce(() => {
      throw new ApiError(409, 'send the document');
    });
    await send('second');

    expect(sentDocuments()).toEqual(['v1', undefined, 'v1']);
    expect(stream.mock.calls[2][0].message).toBe('second');
  });

  it('a message refused because another pane switched the conversation sends the document next time', async () => {
    history.mockResolvedValue({ thread_id: 't-1', messages: [] });
    await send('first');
    // Another pane reopened an earlier conversation, which may hold an older copy.
    stream.mockImplementationOnce(() => {
      throw new ApiError(412, 'switched');
    });
    history.mockResolvedValue({ thread_id: 't-past', messages: [] });
    await send('second');
    await send('second, again');

    expect(sentDocuments()).toEqual(['v1', undefined, 'v1']);
    expect(stream.mock.calls.map(([options]) => options.threadId)).toEqual([null, 't-1', 't-past']);
  });

  it('a conversation another pane switched to mid-turn gets the document with the next message', async () => {
    history.mockResolvedValue({ thread_id: 't-1', messages: [] });
    await send('first');
    // The turn ends normally, but another pane reopened an earlier one meanwhile.
    history.mockResolvedValue({ thread_id: 't-past', messages: [] });
    await send('second');
    await send('third');

    expect(sentDocuments()).toEqual(['v1', undefined, 'v1']);
    expect(stream.mock.calls.map(([options]) => options.threadId)).toEqual([null, 't-1', 't-past']);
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

  it('sends to the document as it is now named, with the document again', async () => {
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
    // Another key is another conversation: it has not been sent this document.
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

  it('names the card a paused answer waits on, and carries the answer on through resume', async () => {
    history.mockResolvedValue({ thread_id: 't', messages: [], pending_suggestion_id: 'card-1' });
    await rendered?.unmount();
    rendered = await renderInto(withQueryClient(testQueryClient(), <Probe seenRef={seen} />));
    await flush();

    expect(seen.current!.pendingSuggestionId).toBe('card-1');

    history.mockResolvedValue({ thread_id: 't', messages: [], pending_suggestion_id: null });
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

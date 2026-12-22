import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// `lib/api` reads the env when it loads, so point it at a non-default host before any import.
vi.hoisted(() => {
  process.env.NEXT_PUBLIC_API_URL = 'http://api.test:8087';
});

import {
  AssistantRuntimeProvider,
  useExternalStoreRuntime,
  useRemoteThreadListRuntime,
  type ThreadMessage,
} from '@assistant-ui/react';
import { act, startTransition, use, useLayoutEffect } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiConfig } from '@/components/api-config';
import { dbThreadListAdapter } from '@/components/chat/db-thread-list-adapter';
import { ApiError } from '@/lib/api-error';
import { listThreadsApiChatThreadsGet } from '@/lib/generated-api';
import { flush, renderInto, type Rendered } from '@/lib/test-render';

const auth = vi.hoisted(() => ({
  accessToken: 'first-token' as string | undefined,
  /** Every token ApiConfig read from the session, committed or not. */
  reads: [] as (string | undefined)[],
}));

vi.mock('next-auth/react', () => ({
  useSession: () => {
    auth.reads.push(auth.accessToken);
    return {
      status: 'authenticated',
      data: { accessToken: auth.accessToken, expires: '2999-01-01T00:00:00.000Z', user: {} },
      update: async () => null,
    };
  },
}));

/** Fetches the moment it mounts, before any passive effect in the tree has run. */
function EarlyFetcher() {
  useLayoutEffect(() => {
    void listThreadsApiChatThreadsGet().catch(() => undefined);
  }, []);
  return null;
}

const noMessages: ThreadMessage[] = [];

function useEmptyThreadRuntime() {
  return useExternalStoreRuntime({ messages: noMessages, onNew: async () => undefined });
}

/** The chat page's thread list (`ChatAssistant`), which assistant-ui loads on its own schedule after mounting. */
function ChatThreadList() {
  const runtime = useRemoteThreadListRuntime({ runtimeHook: useEmptyThreadRuntime, adapter: dbThreadListAdapter });
  return <AssistantRuntimeProvider runtime={runtime}>{null}</AssistantRuntimeProvider>;
}

const never = new Promise<never>(() => undefined);

/** Suspends forever, so a transition that renders it never commits. */
function Suspends() {
  return use(never);
}

function app(accessToken: string | undefined) {
  auth.accessToken = accessToken;
  return (
    <>
      <ApiConfig />
      <EarlyFetcher />
    </>
  );
}

describe('ApiConfig', () => {
  let fetchMock: ReturnType<typeof vi.fn<(input: Request) => Promise<Response>>>;
  let rendered: Rendered | undefined;

  beforeEach(() => {
    fetchMock = vi.fn(async () => Response.json([]));
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(async () => {
    await rendered?.unmount();
    rendered = undefined;
    vi.unstubAllGlobals();
  });

  it('sends a fetch made on first mount to the configured host with the session token', async () => {
    rendered = await renderInto(app('first-token'));
    await flush();

    const request = fetchMock.mock.calls[0][0];
    expect(request.url).toBe('http://api.test:8087/api/chat/threads');
    expect(request.headers.get('Authorization')).toBe('Bearer first-token');
  });

  // assistant-ui 0.15.35 loaded the thread list before the client had its host and token, so a hard load of /chat
  // showed an empty sidebar. A token no earlier test set shows the load waited for this mount's ApiConfig.
  it("sends assistant-ui's first thread-list load to the configured host with the session token", async () => {
    auth.accessToken = 'chat-token';
    rendered = await renderInto(
      <>
        <ApiConfig />
        <ChatThreadList />
      </>,
    );
    await flush();

    const request = fetchMock.mock.calls[0][0];
    expect(request.url).toBe('http://api.test:8087/api/chat/threads');
    expect(request.headers.get('Authorization')).toBe('Bearer chat-token');
  });

  it('uses the refreshed token once the session changes', async () => {
    rendered = await renderInto(app('first-token'));
    await rendered.rerender(app('second-token'));
    fetchMock.mockClear();

    await listThreadsApiChatThreadsGet();

    expect(fetchMock.mock.calls[0][0].headers.get('Authorization')).toBe('Bearer second-token');
  });

  it('turns a failed response into an ApiError from the first request on', async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ detail: 'Not found' }, { status: 404 }));

    const error = await listThreadsApiChatThreadsGet().catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404 });
  });

  it.each([
    ['another session', 'second-token'],
    ['a logout', undefined],
  ])('keeps the committed token while a render for %s is left uncommitted', async (_, nextToken) => {
    const container = document.createElement('div');
    const root = createRoot(container);
    await act(async () => root.render(app('first-token')));
    auth.reads = [];

    // A transition whose tree suspends renders ApiConfig with the new token but never commits it.
    auth.accessToken = nextToken;
    await act(async () =>
      startTransition(() =>
        root.render(
          <>
            {app(nextToken)}
            <Suspends />
          </>,
        ),
      ),
    );
    expect(auth.reads).toContain(nextToken);
    fetchMock.mockClear();
    await listThreadsApiChatThreadsGet();
    expect(fetchMock.mock.calls[0][0].headers.get('Authorization')).toBe('Bearer first-token');

    // An urgent update to the committed session discards the transition.
    await act(async () => root.render(app('first-token')));
    fetchMock.mockClear();
    await listThreadsApiChatThreadsGet();
    expect(fetchMock.mock.calls[0][0].headers.get('Authorization')).toBe('Bearer first-token');

    await act(async () => root.unmount());
  });
});

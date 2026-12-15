import type { ChatSuggestion, HandoffView, PaneCheck, WordChatThreadSummary } from '@/lib/generated-api';
import {
  conversationFor,
  cardFor,
  pastConversationsFor,
  previewReply,
  type FakeConversation,
  type FakeMessage,
} from './fake-conversation';
import type { PreviewScenario } from './scenario';

/**
 * The add-in's API as the pane preview answers it, in the browser: every request under
 * `/api/microsoft/word/` is answered from memory, in the shapes the real routes return
 * (`lib/api/routers/microsoft/word.py`, `word_chat.py`). Anything else goes out as usual.
 *
 * Stateful, as the backend is: a message sent is stored and answered, a card dismissed
 * stays dismissed, New chat starts over and keeps the conversation among the past ones,
 * which can be reopened. A reload starts the scenario again.
 */

export const PREVIEW_DOCUMENT_URL = 'https://contoso.sharepoint.com/sites/Policy/Shared%20Documents/Draft.docx';
const WORD = '/api/microsoft/word';

const CHECKS: PaneCheck[] = [
  {
    skill: 'abbreviation-scan',
    name: 'Abbreviations',
    description: 'Defined at first use, listed, used consistently.',
  },
  {
    skill: 'figures-tables-check',
    name: 'Figures & Tables',
    description: 'Titled, numbered and referenced in the text.',
  },
  { skill: 'advocacy-tone', name: 'Advocacy Tone', description: 'Neutral, objective language throughout.' },
];

function handoff(id: string, url: string, name: string, comments: number, edits: number): HandoffView {
  return {
    id,
    status: 'pending',
    document_name: name,
    document_url: url,
    items: {
      comments: Array.from({ length: comments }, (_, i) => ({
        quote: `the scenarios differ in many ways${i ? ` (${i + 1})` : ''}`,
        comment: 'Say how they differ, or cite where the reader can find out.',
      })),
      edits: Array.from({ length: edits }, () => ({
        quote: 'It is important to note that the scenarios',
        replacement: 'The scenarios',
      })),
    },
    created_at: new Date('2026-10-22T14:14:00Z'),
  };
}

function teamsHandoffs(scenario: PreviewScenario): { here: HandoffView[]; elsewhere: HandoffView[] } {
  const here = ['here', 'both'].includes(scenario.waiting)
    ? [
        handoff('teams-1', PREVIEW_DOCUMENT_URL, 'Draft.docx', 2, 1),
        handoff('teams-2', PREVIEW_DOCUMENT_URL, 'Draft.docx', 1, 0),
      ]
    : [];
  const other = 'https://contoso.sharepoint.com/sites/Policy/Shared%20Documents/v3-cern-for-ai.docx';
  const elsewhere = ['elsewhere', 'both'].includes(scenario.waiting)
    ? [handoff('teams-3', other, 'v3-cern-for-ai.docx', 3, 0)]
    : [];
  return { here, elsewhere };
}

type State = {
  /** The current conversation's id: one is given when its first message is sent. */
  id: string | null;
  messages: FakeMessage[];
  pending: string | null;
  createdAt: Date;
  lastTurnAt: Date;
  /** The conversations set aside, by New chat or by reopening another. */
  past: FakeConversation[];
  cards: Map<string, ChatSuggestion>;
  handoffs: { here: HandoffView[]; elsewhere: HandoffView[] };
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

const NO_CONTENT = () => new Response(null, { status: 204 });

const aborted = () => new DOMException('The request was aborted.', 'AbortError');

const NO_API_KEY =
  'Draft Detective needs your OpenAI API key to answer. Sign in to https://draftdetective.example.com/account ' +
  "with this Microsoft account's email address and add it there, then ask again.";

/**
 * A server-sent event stream of `events`, paced like a model typing. Stopped as a real
 * request is when `signal` aborts (the pane's Stop). `onComplete` runs once every event
 * was sent: only then does the backend have the whole answer to store.
 */
function eventStream(events: object[], signal: AbortSignal | undefined, onComplete: () => void): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream({
    async start(controller) {
      for (const event of events) {
        await new Promise((resolve) => setTimeout(resolve, 'v' in event ? 25 : 120));
        if (signal?.aborted) {
          controller.error(aborted());
          return;
        }
        controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
      }
      onComplete();
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
}

/** A request's body as the routes read it: a form for a message, JSON text otherwise. */
async function requestBody(request: Request): Promise<BodyInit | null> {
  const json = request.headers.get('Content-Type')?.includes('application/json');
  return json ? request.text() : request.formData().catch(() => null);
}

// Once per page load: a second install would wrap the first and start its state over.
// Each scenario is a page load of its own (`pane-preview.tsx`).
let installed = false;

/** Answer the add-in's API from memory for this page, for as long as it is open. */
export function installFakeApi(scenario: PreviewScenario): void {
  if (installed) return;
  installed = true;
  const conversation = conversationFor(scenario.chat);
  const state: State = {
    id: conversation.messages.length ? 'preview-thread' : null,
    messages: conversation.messages,
    pending: conversation.pending,
    createdAt: new Date(),
    lastTurnAt: new Date(),
    past: pastConversationsFor(scenario.chat),
    cards: new Map(conversation.pending ? [[conversation.pending, cardFor(conversation.pending)]] : []),
    handoffs: teamsHandoffs(scenario),
  };
  const real = window.fetch.bind(window);

  async function answer(
    path: string,
    method: string,
    body: BodyInit | null | undefined,
    signal: AbortSignal | undefined,
  ): Promise<Response> {
    if (path === `${WORD}/features`) return json({ teams: scenario.teams });
    if (path === `${WORD}/handoffs`) return json(state.handoffs);
    const handoffAction = path.match(new RegExp(`^${WORD}/handoffs/([^/]+)/(started|applied|dismissed)$`));
    if (handoffAction) return settle(handoffAction[1], handoffAction[2]);
    if (path === `${WORD}/chat/checks`) return json(CHECKS);
    if (path === `${WORD}/chat/thread`) {
      return json({
        thread_id: state.id,
        messages: state.messages,
        pending_suggestion_id: state.pending,
      });
    }
    const suggestion = path.match(new RegExp(`^${WORD}/chat/suggestions/([^/]+)$`));
    if (suggestion) {
      const card = state.cards.get(suggestion[1]);
      return card ? json(card) : json({ detail: 'No suggestions with that id' }, 404);
    }
    if (path === `${WORD}/chat/threads`) return json(listed());
    if (path === `${WORD}/chat/thread/clear` && method === 'POST') {
      setAside();
      return NO_CONTENT();
    }
    if (path === `${WORD}/chat/thread/open` && method === 'POST') return reopen(body);
    if (path === `${WORD}/chat/thread/stream` && method === 'POST') return stream(body, signal);
    if (path === `${WORD}/chat/thread/resume` && method === 'POST') return resume(signal);
    return json({ detail: `The preview does not answer ${method} ${path}` }, 404);
  }

  /** The current conversation, as the past ones are kept. */
  function current(): FakeConversation | null {
    if (!state.id) return null;
    const { id, messages, pending, createdAt, lastTurnAt } = state;
    return { id, messages, pending, createdAt, lastTurnAt };
  }

  function listed(): WordChatThreadSummary[] {
    const now = current();
    return [...(now ? [now] : []), ...state.past]
      .sort((a, b) => b.lastTurnAt.getTime() - a.lastTurnAt.getTime())
      .map((c) => ({
        id: c.id,
        title: String(c.messages.find((m) => m.type === 'human')?.content ?? '') || null,
        created_at: c.createdAt,
        last_turn_at: c.lastTurnAt,
        current: c.id === state.id,
      }));
  }

  function setAside(): void {
    const now = current();
    if (now) state.past = [...state.past, now];
    Object.assign(state, { id: null, messages: [], pending: null, createdAt: new Date(), lastTurnAt: new Date() });
  }

  function reopen(body: BodyInit | null | undefined): Response {
    const { thread_id: id } = JSON.parse(String(body ?? '{}')) as { thread_id?: string };
    // As the real route: reopening the current one changes nothing.
    if (id && id === state.id) return NO_CONTENT();
    const found = state.past.find((c) => c.id === id);
    if (!found) return json({ detail: 'No conversation with that id about this document' }, 404);
    setAside();
    state.past = state.past.filter((c) => c !== found);
    Object.assign(state, found);
    return NO_CONTENT();
  }

  function settle(id: string, action: string): Response {
    const card = state.cards.get(id);
    if (card && action === 'started') card.status = 'applying';
    if (card && action === 'dismissed') card.status = 'dismissed';
    if (action === 'dismissed' || action === 'applied') {
      state.handoffs = {
        here: state.handoffs.here.filter((h) => h.id !== id),
        elsewhere: state.handoffs.elsewhere.filter((h) => h.id !== id),
      };
    }
    return NO_CONTENT();
  }

  function stream(body: BodyInit | null | undefined, signal: AbortSignal | undefined): Response {
    if (!scenario.key) return json({ detail: NO_API_KEY }, 403);
    const form = body instanceof FormData ? body : null;
    const text = String(form?.get('message') ?? '');
    const id = String(form?.get('message_id') ?? crypto.randomUUID());
    // The question is stored as the turn starts; the answer once all of it was sent.
    state.id ??= `preview-${crypto.randomUUID().slice(0, 8)}`;
    state.lastTurnAt = new Date();
    state.messages = [...state.messages, { id, type: 'human', content: text, additional_kwargs: { attachments: [] } }];
    const reply = previewReply(text);
    return eventStream(reply.events, signal, () => {
      state.messages = [...state.messages, ...reply.stored];
      if (reply.card) {
        state.pending = reply.card;
        state.cards.set(reply.card, cardFor(reply.card));
      }
    });
  }

  function resume(signal: AbortSignal | undefined): Response {
    // As the real route: refused before anything changes, so the card still waits.
    if (!scenario.key) return json({ detail: NO_API_KEY }, 403);
    const card = state.pending ? state.cards.get(state.pending) : undefined;
    const said = card?.status === 'dismissed' ? 'Understood: I left those out.' : 'Those are in the document now.';
    const reply = previewReply(said, true);
    return eventStream(reply.events, signal, () => {
      state.pending = null;
      state.messages = [...state.messages, ...reply.stored];
    });
  }

  window.fetch = async (input, init) => {
    const request = input instanceof Request ? input : null;
    const url = new URL(request?.url ?? (input instanceof URL ? input.href : String(input)), window.location.href);
    if (!url.pathname.startsWith(WORD)) return real(input, init);
    const method = (init?.method ?? request?.method ?? 'GET').toUpperCase();
    const signal = init?.signal ?? request?.signal ?? undefined;
    if (signal?.aborted) throw aborted();
    return answer(url.pathname, method, init?.body ?? (request?.body ? await requestBody(request) : null), signal);
  };
}

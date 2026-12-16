import { AddinSession } from '@/components/addin/addin-sign-in';
import { documentFile, fingerprint, selectedText } from '@/lib/addin/pane-document';
import { streamWordChatResume, streamWordChatTurn, withDocumentOnRequest } from '@/lib/addin/word-chat-stream';
import { getErrorMessage, isApiError } from '@/lib/api-error';
import type { ChatStreamEvent } from '@/lib/chat/stream';
import { ChatMessage, convertChatMessage, TurnAccumulator, userMessage } from '@/lib/chat/turn';
import { getThreadApiMicrosoftWordChatThreadGet } from '@/lib/generated-api';
import {
  AppendMessage,
  AssistantRuntime,
  useExternalMessageConverter,
  useExternalStoreRuntime,
} from '@assistant-ui/react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useRef, useState } from 'react';

type PaneDocument = { file: Blob; fingerprint: string };

/** The conversation as the backend holds it, and the card its answer is paused on. */
export type PaneHistory = { threadId: string | null; messages: ChatMessage[]; pendingSuggestionId: string | null };

const EMPTY: PaneHistory = { threadId: null, messages: [], pendingSuggestionId: null };

/**
 * The conversation the pane shows, chosen under a document key: `threadId` null is a new
 * chat not started yet. Under another key nothing is chosen, so the latest is shown.
 */
type Choice = { url: string; threadId: string | null };

const inWord = () => typeof Office !== 'undefined' && !!Office.context?.document;

/**
 * The document and selection to send with a message. Outside Word there are neither.
 * Inside Word a failed read stops the message: sending without the document would let
 * the agent answer from an older copy, as if nothing had been edited.
 */
async function readPane(): Promise<{ document: PaneDocument | null; selection: string }> {
  try {
    const file = await documentFile();
    const selection = await selectedText().catch(() => '');
    return { document: { file, fingerprint: await fingerprint(file) }, selection };
  } catch (error) {
    if (inWord()) throw new Error('Could not read the document from Word. Try again.', { cause: error });
    return { document: null, selection: '' };
  }
}

function messageText(message: AppendMessage): string {
  return message.content.map((part) => (part.type === 'text' ? part.text : '')).join('');
}

/**
 * The runtime for the pane's conversation about this document.
 *
 * Built like the /chat page's (`components/chat/chat-assistant.tsx`): the history is
 * the backend's, the turn in flight is accumulated from the stream and replaced by the
 * server's copy once it ends.
 *
 * The pane says which conversation it shows, and the backend keeps no other notion of
 * one: opened afresh, the pane shows the one with the most recent message, `newChat`
 * shows an empty one that its first message starts, and `open` shows any of the
 * earlier ones (`past-conversations.tsx` lists them). Every message and resume names the
 * conversation shown, so another pane on the same document never moves it.
 *
 * The document goes with a message only when this pane already sent the same copy to
 * the same conversation. A new chat, another conversation or a reload sends it again.
 *
 * An answer can pause on its card (the agent's `ask_to_apply`): the stream ends with an
 * `interrupt`, the history names the card it waits on, and `resume` carries the answer
 * on once the card is applied or dismissed.
 */
export function useWordChatRuntime(
  session: AddinSession,
  documentUrl: string,
  // The key as it is now: a first save or Save As changes it while the pane is open,
  // and nothing re-renders the pane when it does, so a message reads it as it is sent.
  currentDocumentUrl: () => string = () => documentUrl,
) {
  const { email, authorize, expire } = session;
  const queryClient = useQueryClient();
  const keyFor = (url: string, threadId: string | null | undefined) =>
    ['addin-chat', email, url, threadId === undefined ? 'latest' : (threadId ?? 'new')] as const;

  const fetchHistory = async (url: string, threadId: string | null): Promise<PaneHistory> => {
    try {
      const history = await getThreadApiMicrosoftWordChatThreadGet({
        query: threadId ? { url, thread_id: threadId } : { url },
        headers: { Authorization: await authorize() },
      });
      return {
        threadId: history.thread_id ?? null,
        messages: history.messages as ChatMessage[],
        pendingSuggestionId: history.pending_suggestion_id ?? null,
      };
    } catch (error) {
      if (isApiError(error, 401)) expire();
      throw error;
    }
  };

  const [choice, setChoice] = useState<Choice | null>(null);
  const chosen = choice?.url === documentUrl ? choice.threadId : undefined;
  const history = useQuery({
    queryKey: keyFor(documentUrl, chosen),
    queryFn: () => (chosen === null ? EMPTY : fetchHistory(documentUrl, chosen ?? null)),
    staleTime: Infinity,
    retry: false,
  });
  const threadId = chosen !== undefined ? chosen : (history.data?.threadId ?? null);
  const [inflight, setInflight] = useState<ChatMessage[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  // The card the answer was paused on while it carries on, null when it is not.
  const [resumedCard, setResumedCard] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  // The document this pane last sent, and to which conversation.
  const sentRef = useRef<{ threadId: string; fingerprint: string } | null>(null);

  const messages = useMemo(() => [...(history.data?.messages ?? []), ...inflight], [history.data, inflight]);
  const threadMessages = useExternalMessageConverter({ callback: convertChatMessage, messages, isRunning });

  /**
   * Show this conversation from now on, with the copy just read. Shown even when it could
   * not be read: the next message must still go there, not start another. Its local turn
   * then stays on screen over what the pane already had of it: kept under its id, or
   * shown as the latest when the pane opened on it.
   */
  const show = (url: string, shown: string, stored: PaneHistory | null) => {
    const onScreen = history.data?.threadId === shown ? history.data : undefined;
    queryClient.setQueryData<PaneHistory>(
      keyFor(url, shown),
      (old) => stored ?? old ?? onScreen ?? { ...EMPTY, threadId: shown },
    );
    setChoice({ url, threadId: shown });
  };

  /**
   * Stream one run of the agent into the thread: a new message, or the rest of a paused
   * answer. The stored copy of the conversation it ran in (`ranOn`, none when it never
   * started one) replaces the local one once it ends, as on /chat.
   */
  const run = async (
    turn: TurnAccumulator,
    open: (signal: AbortSignal) => Promise<AsyncGenerator<ChatStreamEvent>>,
    shown: (turn: TurnAccumulator) => ChatMessage[],
    url: string,
    ranOn: () => string | null,
  ) => {
    const controller = new AbortController();
    abortRef.current = controller;
    setInflight(shown(turn));
    setIsRunning(true);

    let completed = false;
    try {
      for await (const event of await open(controller.signal)) {
        turn.apply(event);
        setInflight(shown(turn));
        if (event.t === 'error') throw new Error(event.v);
      }
      completed = true;
    } catch (error) {
      if (isApiError(error, 401)) expire();
      if (controller.signal.aborted) turn.cancel();
      else turn.fail(getErrorMessage(error, 'The turn failed.'));
      setInflight(shown(turn));
    } finally {
      // As on /chat: the stored turn replaces the local one in a single render, and
      // after a failure only the assistant side, with its status, stays local.
      const thread = ranOn();
      const stored = thread ? await fetchHistory(url, thread).catch(() => null) : null;
      if (thread) show(url, thread, stored);
      setInflight(completed && stored ? [] : stored ? turn.assistantMessages : shown(turn));
      setIsRunning(false);
    }
  };

  const onNew = async (message: AppendMessage) => {
    const text = messageText(message);
    const user = userMessage(text, []);
    const url = currentDocumentUrl();
    // Under another key the backend knows another document, with conversations of its own.
    const sendTo = url === documentUrl ? threadId : null;
    // The conversation the message went to: a new one is named as the answer starts.
    let ranOn = sendTo;
    await run(
      new TurnAccumulator(user),
      async (signal) => {
        const { document, selection } = await readPane();
        const sent = sentRef.current;
        const known = !!sendTo && sent?.threadId === sendTo && sent.fingerprint === document?.fingerprint;
        const authorization = await authorize();
        const open = (withDocument: boolean) =>
          streamWordChatTurn({
            authorization,
            url,
            message: text,
            messageId: user.id,
            document: withDocument ? document?.file : undefined,
            selection,
            threadId: sendTo,
            onThread: (id) => {
              ranOn = id;
            },
            signal,
          });
        return markSent(withDocumentOnRequest(open, !!document && !known, !!document), document, () => ranOn);
      },
      (turn) => turn.messages,
      url,
      () => ranOn,
    );
  };

  /** The document is mounted before the first event, so from then on it counts as sent. */
  async function* markSent(
    events: AsyncGenerator<ChatStreamEvent>,
    document: PaneDocument | null,
    ranOn: () => string | null,
  ) {
    for await (const event of events) {
      const thread = ranOn();
      if (document && thread) sentRef.current = { threadId: thread, fingerprint: document.fingerprint };
      yield event;
    }
  }

  /** Carry the paused answer on: its card has been applied or dismissed. */
  const resume = async () => {
    // The question is already stored; only the agent's side of the rest is shown.
    const placeholder = userMessage('', []);
    // Only a conversation that exists can be paused on a card.
    const paused = threadId;
    if (!paused) return;
    setResumedCard(history.data?.pendingSuggestionId ?? '');
    try {
      await run(
        new TurnAccumulator(placeholder),
        async (signal) =>
          streamWordChatResume({ authorization: await authorize(), url: documentUrl, threadId: paused, signal }),
        (turn) => turn.assistantMessages,
        documentUrl,
        () => paused,
      );
    } finally {
      setResumedCard(null);
    }
  };

  /** Show an empty conversation; its first message starts it. */
  const newChat = () => {
    setInflight([]);
    setChoice({ url: documentUrl, threadId: null });
  };

  /** Show an earlier conversation about this document, read afresh: other panes may have added to it. */
  const open = useMutation({
    mutationFn: (id: string) =>
      queryClient.fetchQuery({
        queryKey: keyFor(documentUrl, id),
        queryFn: () => fetchHistory(documentUrl, id),
        staleTime: 0,
        retry: false,
      }),
    onSuccess: (_stored, id) => {
      // Another pane may have sent it another copy of the document since this one did.
      sentRef.current = null;
      setInflight([]);
      setChoice({ url: documentUrl, threadId: id });
    },
  });

  const runtime: AssistantRuntime = useExternalStoreRuntime({
    isRunning,
    isLoading: history.isLoading,
    messages: threadMessages,
    onNew,
    onCancel: async () => abortRef.current?.abort(),
  });
  return {
    runtime,
    /** The conversation the pane shows, once there is one. */
    threadId,
    newChat,
    open,
    resume,
    resuming: resumedCard !== null,
    resumedCard: resumedCard || null,
    pendingSuggestionId: isRunning ? null : (history.data?.pendingSuggestionId ?? null),
    historyError: history.error,
  };
}

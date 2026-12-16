import { baseUrl } from '@/lib/api';
import { apiErrorFrom, isApiError } from '@/lib/api-error';
import { ChatStreamEvent, parseEventStream } from '@/lib/chat/stream';
import type { WordChatResumeRequest } from '@/lib/generated-api';

type WordChatTurnOptions = {
  authorization: string;
  /** The document URL Word reports, or `chatDocumentKey`'s `unsaved:<id>` for a document never saved. */
  url: string;
  message: string;
  /** The id the pane already shows the message under; the backend stores it as given. */
  messageId: string;
  /** The document's .docx, when it changed since it was last sent in this thread. */
  document?: Blob;
  selection?: string;
  /** The conversation the pane shows. Left out, the message starts a new one (`new_conversation`). */
  threadId?: string | null;
  /** Told the conversation the message went to, before the first event: a new one has no id until then. */
  onThread?: (threadId: string) => void;
  signal?: AbortSignal;
};

/**
 * Stream one turn of the add-in's chat, as the same events the /chat page reads
 * (`lib/chat/stream.ts`). Signed in as the pane's Microsoft account rather than a
 * Draft Detective session, so the header is passed in. A refusal is an `ApiError`, so a
 * 401 can send the pane back to sign in.
 */
export async function* streamWordChatTurn({
  authorization,
  url,
  message,
  messageId,
  document,
  selection,
  threadId,
  onThread,
  signal,
}: WordChatTurnOptions): AsyncGenerator<ChatStreamEvent> {
  const form = new FormData();
  form.append('url', url);
  form.append('message', message);
  form.append('message_id', messageId);
  if (selection) form.append('selection', selection);
  // Said outright: a request naming neither goes to the latest one, for panes loaded
  // before the pane named its conversation.
  if (threadId) form.append('thread_id', threadId);
  else form.append('new_conversation', 'true');
  if (document) form.append('document', document, 'document.docx');
  const response = await fetch(`${baseUrl}/api/microsoft/word/chat/thread/stream`, {
    method: 'POST',
    // No Content-Type: the browser sets the multipart boundary itself.
    headers: { Accept: 'text/event-stream', Authorization: authorization },
    body: form,
    signal,
  });
  if (!response.ok || !response.body) throw await apiErrorFrom(response);
  const thread = response.headers.get('X-Thread-Id');
  if (thread) onThread?.(thread);
  yield* parseEventStream(response.body);
}

/**
 * Carry on an answer that paused on its card, once the card is applied or dismissed.
 * The same events as a turn; the agent reads the card's outcome itself. `threadId` is the
 * conversation the pane shows, whose answer is paused.
 */
export async function* streamWordChatResume({
  authorization,
  url,
  threadId,
  signal,
}: {
  authorization: string;
  url: string;
  threadId: string;
  signal?: AbortSignal;
}): AsyncGenerator<ChatStreamEvent> {
  const body: WordChatResumeRequest = { url, thread_id: threadId };
  const response = await fetch(`${baseUrl}/api/microsoft/word/chat/thread/resume`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', Authorization: authorization },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) throw await apiErrorFrom(response);
  yield* parseEventStream(response.body);
}

/**
 * A turn's events, sent again with the document when the server answers that the
 * conversation does not have it (409): a new one, or one whose first answer failed before
 * storing it.
 *
 * Only before the first event: the refusal comes before anything runs, so nothing of
 * the first try is stored.
 */
export async function* withDocumentOnRequest(
  open: (withDocument: boolean) => AsyncGenerator<ChatStreamEvent>,
  withDocument: boolean,
  canAddDocument: boolean,
): AsyncGenerator<ChatStreamEvent> {
  let started = false;
  try {
    for await (const event of open(withDocument)) {
      started = true;
      yield event;
    }
  } catch (error) {
    if (started || withDocument || !canAddDocument || !isApiError(error, 409)) throw error;
    yield* open(true);
  }
}

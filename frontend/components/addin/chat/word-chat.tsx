'use client';

import { AddinSession } from '@/components/addin/addin-sign-in';
import { FeedbackLink } from '@/components/addin/feedback-link';
import { Button } from '@/components/ui/button';
import { Thread } from '@/components/assistant-ui/elements/thread.aui';
import { chatDocumentKey } from '@/lib/addin/pane-document';
import { cn } from '@/lib/utils';
import { AssistantRuntimeProvider, useAuiState } from '@assistant-ui/react';
import { UseMutationResult } from '@tanstack/react-query';
import { History, Plus } from 'lucide-react';
import { useMemo, useState } from 'react';
import { PastConversations } from './past-conversations';
import { PANE_CONFIG, PANE_THREAD_COMPONENTS } from './pane-thread-config';
import { AddinSessionContext, PausedAnswerContext } from './session-context';
import { useWordChatRuntime } from './use-word-chat-runtime';

/**
 * The pane's chat with Draft Detective about the open document: one current conversation
 * per document. New chat sets it aside to start again, and the list of past conversations
 * brings any of them back.
 */
function readDocumentKey(): string {
  return chatDocumentKey(typeof Office !== 'undefined' ? (Office.context.document?.url ?? '') : '');
}

export function WordChat({ session }: { session: AddinSession }) {
  const [documentUrl, setDocumentUrl] = useState(readDocumentKey);
  // Read as each message is sent: a first save or Save As changes it with no event.
  const currentDocumentUrl = () => {
    const now = readDocumentKey();
    if (now !== documentUrl) setDocumentUrl(now);
    return now;
  };
  const { runtime, clear, open, resume, resuming, resumedCard, pendingSuggestionId, historyError } = useWordChatRuntime(
    session,
    documentUrl,
    currentDocumentUrl,
  );
  const paused = useMemo(
    () => ({ pendingSuggestionId, resume, resuming, resumedCard }),
    [pendingSuggestionId, resume, resuming, resumedCard],
  );
  const [listing, setListing] = useState(false);

  // A reopen that failed earlier is not news the next time the list is shown.
  const showList = () => {
    open.reset();
    setListing(true);
  };

  const openConversation = (threadId: string, current: boolean) => {
    if (current) setListing(false);
    else open.mutate(threadId, { onSuccess: () => setListing(false) });
  };

  return (
    <AddinSessionContext.Provider value={session}>
      <PausedAnswerContext.Provider value={paused}>
        <AssistantRuntimeProvider runtime={runtime} config={PANE_CONFIG}>
          <div className="flex min-h-0 flex-1 flex-col">
            {listing ? (
              // Not back while a conversation reopens: a message sent meanwhile could land
              // in either one, and the reopened one's history is still loading.
              <ListHeader onBack={() => setListing(false)} disabled={open.isPending} />
            ) : (
              <ChatHeader clear={clear} failed={!!historyError} onList={showList} />
            )}
            {listing && (
              <div className="min-h-0 flex-1 overflow-y-auto">
                {open.error && (
                  <p className="px-3 pt-2 text-xs text-destructive">Could not open that conversation. Try again.</p>
                )}
                <PastConversations
                  session={session}
                  documentUrl={documentUrl}
                  onOpen={openConversation}
                  opening={open.isPending ? (open.variables ?? null) : null}
                />
              </div>
            )}
            {/* Kept mounted behind the list, so the chat comes back as it was left. */}
            <div className={cn('min-h-0 flex-1', listing && 'hidden')}>
              <Thread components={PANE_THREAD_COMPONENTS} />
            </div>
          </div>
        </AssistantRuntimeProvider>
      </PausedAnswerContext.Provider>
    </AddinSessionContext.Provider>
  );
}

const HEADER = 'flex min-h-8 items-center justify-between gap-2 border-b px-3 py-1 text-xs';
const HEADER_BUTTON = 'h-6 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground [&_svg]:size-3.5';

function ListHeader({ onBack, disabled }: { onBack: () => void; disabled: boolean }) {
  return (
    <div className={HEADER}>
      <span className="flex items-center gap-2">
        <Button variant="link" className="h-auto p-0 text-xs font-normal" onClick={onBack} disabled={disabled}>
          ← Chat
        </Button>
        <span className="text-muted-foreground">·</span>
        <span className="font-medium">Past conversations</span>
      </span>
      <FeedbackLink />
    </div>
  );
}

type ChatHeaderProps = {
  clear: UseMutationResult<unknown, Error, void>;
  failed: boolean;
  onList: () => void;
};

/**
 * New chat, and the way to the past conversations. Neither while an answer runs: it
 * would carry on in a conversation the pane no longer shows. No title: the empty chat
 * already says what it is for.
 */
function ChatHeader({ clear, failed, onList }: ChatHeaderProps) {
  const isRunning = useAuiState((s) => s.thread.isRunning);
  const isEmpty = useAuiState((s) => s.thread.isEmpty);

  return (
    <>
      <div className={HEADER}>
        <span className="-ml-2 flex items-center gap-0.5">
          <Button
            size="sm"
            variant="ghost"
            className={HEADER_BUTTON}
            onClick={() => clear.mutate()}
            disabled={isRunning || isEmpty || clear.isPending}
          >
            <Plus aria-hidden />
            New chat
          </Button>
          <Button
            size="sm"
            variant="ghost"
            className={HEADER_BUTTON}
            onClick={onList}
            disabled={isRunning}
            title="Past conversations about this document"
          >
            <History aria-hidden />
            History
          </Button>
        </span>
        <FeedbackLink />
      </div>
      {failed && <p className="border-b px-3 py-1 text-xs text-destructive">Could not load the conversation.</p>}
    </>
  );
}

'use client';

import { AddinSession } from '@/components/addin/addin-sign-in';
import { Button } from '@/components/ui/button';
import { conversationTitle, lastActive } from '@/lib/addin/past-conversations';
import { isApiError } from '@/lib/api-error';
import { listThreadsApiMicrosoftWordChatThreadsGet } from '@/lib/generated-api';
import { cn } from '@/lib/utils';
import { useQuery } from '@tanstack/react-query';
import type { ReactNode } from 'react';

type PastConversationsProps = {
  session: AddinSession;
  documentUrl: string;
  /** The conversation the chat shows, marked in the list. */
  shown: string | null;
  /** Show this conversation in the chat. */
  onOpen: (threadId: string) => void;
  /** The conversation being reopened, while it is. */
  opening: string | null;
};

/**
 * The account's conversations about this document, the latest first: the one in the
 * chat now and those set aside with New chat. The one marked is the one this pane
 * shows, not the server's current one, which another pane may have changed. Read again each time it is shown, since
 * every message and New chat changes it.
 */
export function PastConversations({ session, documentUrl, shown, onOpen, opening }: PastConversationsProps) {
  const { email, authorize, expire } = session;
  const threads = useQuery({
    queryKey: ['addin-chat-threads', email, documentUrl],
    queryFn: async () => {
      try {
        return await listThreadsApiMicrosoftWordChatThreadsGet({
          query: { url: documentUrl },
          headers: { Authorization: await authorize() },
        });
      } catch (error) {
        if (isApiError(error, 401)) expire();
        throw error;
      }
    },
    retry: false,
    staleTime: 0,
  });

  if (threads.isLoading) return <Note>Loading conversations…</Note>;
  if (threads.error) return <Note>Could not load the conversations about this document.</Note>;
  if (!threads.data?.length) return <Note>No conversations about this document yet.</Note>;

  return (
    <ul className="flex flex-col py-1 text-xs">
      {threads.data.map((thread) => (
        <li key={thread.id}>
          <Button
            variant="ghost"
            disabled={opening !== null}
            onClick={() => onOpen(thread.id)}
            className={cn(
              'h-auto w-full flex-col items-start gap-0.5 whitespace-normal rounded-none px-3 py-2 text-left text-xs font-normal',
              thread.id === shown && 'bg-accent/50',
            )}
          >
            <span className="line-clamp-2 break-words">{conversationTitle(thread)}</span>
            <span className="text-muted-foreground">
              {opening === thread.id ? 'Opening…' : lastActive(thread)}
              {thread.id === shown && ' · Open now'}
            </span>
          </Button>
        </li>
      ))}
    </ul>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="px-3 py-2 text-xs text-muted-foreground">{children}</p>;
}

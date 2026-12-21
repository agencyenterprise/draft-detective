'use client';

import { TabError, TabLoading } from '@/components/results/tab-status';
import { AgentTranscript } from '@/components/shared/agent-transcript';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet';
import { withoutImages } from '@/lib/chat/without-images';
import { readReasoningMapConversation, type MapRun } from '@/lib/generated-api';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { MessagesSquare } from 'lucide-react';
import { activeMap, mapsKey } from './queries';

interface ConversationProps {
  projectId: string;
  revision: number;
  item: MapRun;
}

export function MapConversationSheet(props: ConversationProps) {
  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button size="xs" variant="outline" aria-label="Show the conversation">
          <MessagesSquare className="size-3.5" />
          <span className="hidden sm:inline">Show the conversation</span>
        </Button>
      </SheetTrigger>
      <SheetContent className="flex w-full flex-col gap-0 sm:max-w-2xl">
        <SheetHeader className="border-b">
          <SheetTitle>Reasoning map conversation</SheetTitle>
          <SheetDescription>Follow the assignments, replies and decisions behind this map. Read-only.</SheetDescription>
        </SheetHeader>
        <Conversation {...props} />
      </SheetContent>
    </Sheet>
  );
}

// Only follow the running conversation while the sheet is open.
function Conversation({ projectId, revision, item }: ConversationProps) {
  const { run } = item;
  const { data, error } = useQuery({
    queryKey: [...mapsKey(projectId), revision, run.id, 'conversation', run.status],
    queryFn: () =>
      readReasoningMapConversation({
        path: { project_id: projectId, run_id: run.id },
        query: { revision },
      }),
    select: (result) => ({ ...result, messages: withoutImages(result.messages) }),
    placeholderData: keepPreviousData,
    refetchInterval: activeMap(item) ? 3000 : false,
    staleTime: activeMap(item) ? 0 : Infinity,
  });
  if (error) return <TabError what="the conversation" error={error} />;
  if (!data) return <TabLoading label="Loading conversation…" />;
  if (!data.messages.length) {
    return (
      <p role="status" className="p-4 text-sm text-muted-foreground">
        {activeMap(item) ? 'Starting the conversation…' : 'No conversation was saved for this run.'}
      </p>
    );
  }
  return (
    <div className="min-h-0 flex-1 text-sm">
      <AgentTranscript messages={data.messages} />
    </div>
  );
}

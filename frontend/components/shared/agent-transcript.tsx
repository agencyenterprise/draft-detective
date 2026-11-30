'use client';

import { Loader2 } from 'lucide-react';
import dynamic from 'next/dynamic';

function TranscriptLoading() {
  return (
    <div className="flex h-full items-center justify-center p-8" role="status">
      <Loader2 className="mr-2 size-4 animate-spin text-muted-foreground" />
      <span className="text-sm text-muted-foreground">Loading messages…</span>
    </div>
  );
}

/**
 * A run's agent conversation, read-only: what it read and how it worked its way
 * to its results.
 *
 * The assistant-ui runtime behind it is large, and the transcript sits behind a
 * Messages tab or a dialog most visits never open, so it loads when it is first
 * shown rather than with the page.
 */
export const AgentTranscript = dynamic(() => import('./agent-transcript-thread').then((m) => m.AgentTranscriptThread), {
  ssr: false,
  loading: TranscriptLoading,
});

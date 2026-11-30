'use client';

import { Button } from '@/components/ui/button';
import { AlertTriangle, Loader2 } from 'lucide-react';
import dynamic from 'next/dynamic';
import { Component, type ReactNode } from 'react';
import type { AgentTranscriptThreadProps } from './agent-transcript-thread';

function TranscriptLoading() {
  return (
    <div className="flex h-full items-center justify-center p-8" role="status">
      <Loader2 className="mr-2 size-4 animate-spin text-muted-foreground" />
      <span className="text-sm text-muted-foreground">Loading messages…</span>
    </div>
  );
}

/**
 * Keeps a failed load (a tab left open across a deploy, a dropped connection)
 * inside the transcript, so the page around it stays usable. A failed import
 * stays failed for the life of the page, so the way out is a reload.
 */
class TranscriptLoadBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-8" role="alert">
        <span className="flex items-center text-sm text-destructive">
          <AlertTriangle className="mr-2 size-4 shrink-0" />
          Could not load the messages.
        </span>
        <Button variant="outline" size="sm" onClick={() => window.location.reload()}>
          Reload page
        </Button>
      </div>
    );
  }
}

const LazyTranscriptThread = dynamic(() => import('./agent-transcript-thread').then((m) => m.AgentTranscriptThread), {
  ssr: false,
  loading: TranscriptLoading,
});

/**
 * A run's agent conversation, read-only: what it read and how it worked its way
 * to its results.
 *
 * The assistant-ui runtime behind it is large, and the transcript sits behind a
 * Messages tab or a dialog most visits never open, so it loads when it is first
 * shown rather than with the page.
 */
export function AgentTranscript(props: AgentTranscriptThreadProps) {
  return (
    <TranscriptLoadBoundary>
      <LazyTranscriptThread {...props} />
    </TranscriptLoadBoundary>
  );
}

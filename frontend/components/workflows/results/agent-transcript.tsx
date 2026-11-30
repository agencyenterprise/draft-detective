'use client';

import { TabLoading } from '@/components/results/tab-status';
import dynamic from 'next/dynamic';

/**
 * A run's agent conversation, read-only: what it read and how it worked its way
 * to its results.
 *
 * The assistant-ui runtime behind it is about 200 KB gzipped, and the transcript
 * sits behind a Messages tab or a dialog most visits never open, so it loads
 * when it is first shown rather than with the page.
 */
export const AgentTranscript = dynamic(() => import('./agent-transcript-thread').then((m) => m.AgentTranscriptThread), {
  ssr: false,
  loading: () => <TabLoading label="Loading messages…" />,
});

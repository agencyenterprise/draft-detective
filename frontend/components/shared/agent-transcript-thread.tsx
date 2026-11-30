'use client';

import { ReadonlyThread } from '@/components/assistant-ui/readonly-thread';
import { AssistantRuntimeProvider, useExternalMessageConverter, useExternalStoreRuntime } from '@assistant-ui/react';
import { convertLangChainMessages, LangChainMessage } from '@assistant-ui/react-langgraph';
import { useMemo } from 'react';

export interface AgentTranscriptThreadProps {
  messages: unknown[];
  /** Extra classes for the thread's scroll viewport, as `ReadonlyThread` takes them. */
  viewportClassName?: string;
}

/**
 * The transcript itself, with the assistant-ui runtime behind it. Import
 * `AgentTranscript` instead: it loads this module only when it is shown.
 */
export function AgentTranscriptThread({ messages, viewportClassName }: AgentTranscriptThreadProps) {
  const langChainMessages = useMemo(() => messages as LangChainMessage[], [messages]);

  // The converter joins each tool result into its tool call (so finished calls
  // read as done) and merges consecutive steps into one assistant message.
  const threadMessages = useExternalMessageConverter<LangChainMessage>({
    callback: convertLangChainMessages,
    messages: langChainMessages,
    isRunning: false,
  });

  const runtime = useExternalStoreRuntime({
    messages: threadMessages,
    isRunning: false,
    onNew: async () => {},
  });

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ReadonlyThread viewportClassName={viewportClassName} />
    </AssistantRuntimeProvider>
  );
}

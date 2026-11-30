'use client';

import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { AgentTranscript } from '@/components/workflows/results/agent-transcript';

interface AgentMessagesDialogProps {
  messages: Array<{ [key: string]: unknown }>;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
}

export function AgentMessagesDialog({ messages, open, onOpenChange, title }: AgentMessagesDialogProps) {
  // DialogContent mounts its children only while the dialog is open, so the
  // transcript (and the assistant-ui runtime it loads) waits for the first open.
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-5xl h-[80vh] flex flex-col">
        <DialogHeader>
          <DialogTitle className="text-base">{title ?? 'Agent Messages'}</DialogTitle>
        </DialogHeader>
        <div className="flex-1 min-h-0">
          <AgentTranscript messages={messages} />
        </div>
      </DialogContent>
    </Dialog>
  );
}

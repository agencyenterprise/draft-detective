'use client';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { formatDistanceToNow } from 'date-fns';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { causeKey, reasonLabel, summarizeWorkflows, WorkflowCause } from './failures-derive';
import { toDate } from './format';

/**
 * Failed runs grouped by reason and message, most frequent first. A row opens
 * to the full message of its latest run, and can narrow the runs table to it.
 * Narrowed to one workflow, the list leaves out what describes the whole cause.
 */
export function FailureCauses({
  items,
  showWorkflows,
  workflowNames,
  selectedKey,
  onSelect,
}: {
  items: WorkflowCause[];
  showWorkflows: boolean;
  workflowNames: Record<string, string>;
  selectedKey: string | null;
  onSelect: (key: string | null) => void;
}) {
  const [openKey, setOpenKey] = useState<string | null>(null);

  if (items.length === 0) {
    return <p className="text-sm text-muted-foreground">No run failed in this period.</p>;
  }

  return (
    <ul className="divide-y rounded-md border">
      {items.map(({ cause, count }) => {
        const key = causeKey(cause);
        const isOpen = openKey === key;
        const isSelected = selectedKey === key;
        return (
          <li key={key} className={isSelected ? 'bg-muted/60' : undefined}>
            <button
              type="button"
              className="flex w-full items-start gap-3 px-3 py-2.5 text-left hover:bg-muted/40"
              aria-expanded={isOpen}
              onClick={() => setOpenKey(isOpen ? null : key)}
            >
              {isOpen ? (
                <ChevronDown className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
              ) : (
                <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
              )}
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" className="font-normal">
                    {reasonLabel(cause.reason)}
                  </Badge>
                  <span className="break-words font-mono text-xs text-foreground">{cause.signature}</span>
                </div>
                {/* Workflows and last-seen describe the whole cause, so narrowed to one workflow they would mislead. */}
                {showWorkflows && (
                  <p className="text-xs text-muted-foreground">
                    {summarizeWorkflows(cause.workflow_counts, workflowNames)} · last seen{' '}
                    {formatDistanceToNow(toDate(cause.last_seen_at), { addSuffix: true })}
                  </p>
                )}
              </div>
              <span className="shrink-0 tabular-nums text-sm text-[var(--viz-critical)]">
                {count.toLocaleString('en-US')}
              </span>
            </button>
            {isOpen && (
              <div className="space-y-2 px-10 pb-3">
                <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                  {cause.example_message ?? 'The run recorded no message.'}
                </pre>
                <Button variant="outline" size="sm" onClick={() => onSelect(isSelected ? null : key)}>
                  {isSelected ? 'Show all failed runs' : 'Show these runs'}
                </Button>
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

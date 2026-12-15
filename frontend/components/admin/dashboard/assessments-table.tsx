'use client';

import { Badge } from '@/components/ui/badge';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Switch } from '@/components/ui/switch';
import { DashboardFailureCause, WorkflowUsageItem } from '@/lib/generated-api';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { Fragment, useState } from 'react';
import { causeKey, causesForWorkflow, reasonLabel } from './failures-derive';
import { formatDuration, formatPercent } from './format';

/**
 * Runs, outcomes, speed and feedback per workflow type.
 *
 * Internal (dependency) and retired workflows are hidden by default: they are
 * real runs, but neither is something a user picked in this period. A row with
 * failures opens to their causes once `causes` has loaded.
 */
export function AssessmentsTable({
  workflows,
  causes,
  onShowRuns,
}: {
  workflows: WorkflowUsageItem[];
  causes: DashboardFailureCause[] | undefined;
  onShowRuns: (workflowType: string, causeKey: string | null) => void;
}) {
  const [showAll, setShowAll] = useState(false);
  const [openType, setOpenType] = useState<string | null>(null);
  const current = workflows.filter((workflow) => !workflow.is_internal && !workflow.is_retired);
  const rows = showAll ? workflows : current;
  const hiddenCount = workflows.length - current.length;

  return (
    <div className="space-y-3">
      <label className="flex w-fit items-center gap-2 text-sm text-muted-foreground">
        <Switch checked={showAll} onCheckedChange={setShowAll} />
        Include internal and retired workflows ({hiddenCount})
      </label>

      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nothing ran in this period.</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-6" />
              <TableHead>Assessment</TableHead>
              <TableHead className="text-right">Runs</TableHead>
              <TableHead className="text-right">Completed</TableHead>
              <TableHead className="text-right">Failed</TableHead>
              <TableHead className="text-right">Median time</TableHead>
              <TableHead className="text-right">Feedback</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((workflow) => {
              const canOpen = workflow.statuses.failed > 0 && causes !== undefined;
              const isOpen = canOpen && openType === workflow.type;
              return (
                <Fragment key={workflow.type}>
                  <TableRow
                    className={canOpen ? 'cursor-pointer' : undefined}
                    aria-expanded={canOpen ? isOpen : undefined}
                    onClick={canOpen ? () => setOpenType(isOpen ? null : workflow.type) : undefined}
                  >
                    <TableCell className="text-muted-foreground">
                      {canOpen && (isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />)}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{workflow.name}</span>
                        {workflow.is_internal && <Badge variant="secondary">Internal</Badge>}
                        {workflow.is_retired && <Badge variant="outline">Retired</Badge>}
                      </div>
                      <span className="text-xs text-muted-foreground">{workflow.type}</span>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{workflow.runs.toLocaleString('en-US')}</TableCell>
                    <TableCell className="text-right tabular-nums">
                      {formatPercent(workflow.statuses.completed / workflow.runs)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {workflow.statuses.failed > 0 ? (
                        <span className="text-[var(--viz-critical)]">
                          {workflow.statuses.failed.toLocaleString('en-US')}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">0</span>
                      )}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {formatDuration(workflow.median_duration_seconds)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {workflow.thumbs_up + workflow.thumbs_down === 0 ? (
                        <span className="text-muted-foreground">—</span>
                      ) : (
                        <span>
                          <span className="text-[var(--viz-good)]">{workflow.thumbs_up}</span>
                          <span className="text-muted-foreground"> / </span>
                          <span className="text-[var(--viz-critical)]">{workflow.thumbs_down}</span>
                        </span>
                      )}
                    </TableCell>
                  </TableRow>
                  {isOpen && causes && (
                    <TableRow className="hover:bg-transparent">
                      <TableCell />
                      <TableCell colSpan={6} className="whitespace-normal pb-4">
                        <WorkflowCauses
                          causes={causes}
                          workflowType={workflow.type}
                          onShowRuns={(key) => onShowRuns(workflow.type, key)}
                        />
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              );
            })}
          </TableBody>
        </Table>
      )}
    </div>
  );
}

function WorkflowCauses({
  causes,
  workflowType,
  onShowRuns,
}: {
  causes: DashboardFailureCause[];
  workflowType: string;
  onShowRuns: (causeKey: string | null) => void;
}) {
  const items = causesForWorkflow(causes, workflowType);
  if (items.length === 0) {
    return <p className="text-xs text-muted-foreground">The causes have not caught up with these failures yet.</p>;
  }
  return (
    <div className="space-y-2">
      <ul className="space-y-1.5">
        {items.map(({ cause, count }) => (
          <li key={causeKey(cause)} className="flex items-start gap-2 text-xs">
            <span className="w-8 shrink-0 text-right tabular-nums text-[var(--viz-critical)]">{count}</span>
            <Badge variant="outline" className="shrink-0 font-normal">
              {reasonLabel(cause.reason)}
            </Badge>
            <span className="min-w-0 flex-1 break-words font-mono">{cause.signature}</span>
            <button
              type="button"
              className="shrink-0 text-muted-foreground underline hover:text-foreground"
              onClick={() => onShowRuns(causeKey(cause))}
            >
              Show runs
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="text-xs text-muted-foreground underline hover:text-foreground"
        onClick={() => onShowRuns(null)}
      >
        Show every failed run of this assessment
      </button>
    </div>
  );
}

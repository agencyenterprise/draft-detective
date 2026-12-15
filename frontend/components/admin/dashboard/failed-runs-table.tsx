'use client';

import { Badge } from '@/components/ui/badge';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { DashboardFailedRun } from '@/lib/generated-api';
import { format } from 'date-fns';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { Fragment, useState } from 'react';
import { reasonLabel } from './failures-derive';
import { formatDuration, toDate } from './format';

const DOCUMENT_TYPES: Record<string, string> = {
  'application/pdf': 'PDF',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'Word',
  'text/markdown': 'Markdown',
  'text/plain': 'Text',
};

function documentLabel(run: DashboardFailedRun): string {
  const kind = run.document_type ? (DOCUMENT_TYPES[run.document_type] ?? run.document_type) : null;
  if (run.estimated_pages === null) return kind ? `${kind}, no text` : '—';
  const pages = `≈${run.estimated_pages.toLocaleString('en-US')} ${run.estimated_pages === 1 ? 'page' : 'pages'}`;
  return kind ? `${pages} · ${kind}` : pages;
}

function ranFor(run: DashboardFailedRun): string {
  if (!run.started_at) return 'Never started';
  if (!run.failed_at) return '—';
  const seconds = (toDate(run.failed_at).getTime() - toDate(run.started_at).getTime()) / 1000;
  return formatDuration(seconds);
}

/** The failed runs, newest first. A row opens to the full message and the run id to look up in the logs. */
export function FailedRunsTable({ runs }: { runs: DashboardFailedRun[] }) {
  const [openId, setOpenId] = useState<string | null>(null);

  if (runs.length === 0) {
    return <p className="text-sm text-muted-foreground">No failed run matches.</p>;
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-6" />
          <TableHead>When</TableHead>
          <TableHead>Assessment</TableHead>
          <TableHead>User</TableHead>
          <TableHead>Document</TableHead>
          <TableHead>Cause</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {runs.map((run) => {
          const isOpen = openId === run.run_id;
          return (
            <Fragment key={run.run_id}>
              <TableRow
                className="cursor-pointer"
                aria-expanded={isOpen}
                onClick={() => setOpenId(isOpen ? null : run.run_id)}
              >
                <TableCell className="text-muted-foreground">
                  {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                </TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">
                  {format(toDate(run.created_at), 'MMM d, HH:mm')}
                </TableCell>
                <TableCell>{run.workflow_name}</TableCell>
                <TableCell className="max-w-[12rem] truncate" title={run.user_email ?? undefined}>
                  {run.user_name ?? '—'}
                </TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">{documentLabel(run)}</TableCell>
                <TableCell className="max-w-md">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className="shrink-0 font-normal">
                      {reasonLabel(run.reason)}
                    </Badge>
                    <span className="truncate font-mono text-xs" title={run.signature}>
                      {run.signature}
                    </span>
                  </div>
                </TableCell>
              </TableRow>
              {isOpen && (
                <TableRow className="hover:bg-transparent">
                  <TableCell />
                  <TableCell colSpan={5} className="space-y-2 whitespace-normal pb-4">
                    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
                      <dt className="text-muted-foreground">Run id</dt>
                      <dd className="select-all font-mono">{run.run_id}</dd>
                      <dt className="text-muted-foreground">Failed at</dt>
                      <dd className="tabular-nums">
                        {run.failed_at ? format(toDate(run.failed_at), 'MMM d, yyyy HH:mm:ss') : '—'}
                      </dd>
                      <dt className="text-muted-foreground">Ran for</dt>
                      <dd>{ranFor(run)}</dd>
                      <dt className="text-muted-foreground">Model</dt>
                      <dd>{run.model ?? 'Default'}</dd>
                      <dt className="text-muted-foreground">User</dt>
                      <dd>{run.user_email ?? '—'}</dd>
                    </dl>
                    <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                      {run.message ?? 'The run recorded no message.'}
                    </pre>
                  </TableCell>
                </TableRow>
              )}
            </Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}

'use client';

import { Button } from '@/components/ui/button';
import { WorkflowRunCost } from '@/components/workflows/workflow-run-cost';
import { useQueryClient } from '@tanstack/react-query';
import { FolderOpen, Plus } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ConversationSheet } from './conversation-sheet';
import { GuidedSteps } from './guided-steps';
import { REPORT_LIST_KEY, ReportPicker } from './report-picker';
import { useLiveReport } from './use-live-report';

/**
 * The /live-reports page: a published report brought up to date in guided
 * steps. The conversation with the agent runs behind the buttons; the sheet
 * shows it. The open report is in the path, `/live-reports/<id>`: a live report is a
 * project, and the id is its.
 */
export function LiveReportsView({ reportId }: { reportId: string | null }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const report = useLiveReport(reportId);

  const open = (id: string | null) => router.push(id ? `/live-reports/${id}` : '/live-reports');

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b px-6 py-3">
        <h1 className="mr-auto text-lg font-semibold">Live reports</h1>
        <ReportPicker currentId={reportId} currentTitle={report.title} onOpen={open} />
        <Button variant="outline" size="sm" onClick={() => open(null)}>
          <Plus className="size-4" /> New live report
        </Button>
        {reportId && <WorkflowRunCost cost={report.cost} className="text-muted-foreground text-sm" />}
        {/* The report's project: its files, sharing and the other assessments. */}
        {report.projectId && (
          <Button variant="outline" size="sm" asChild>
            <Link href={`/projects/${report.projectId}`}>
              <FolderOpen className="size-4" /> Open as project
            </Link>
          </Button>
        )}
        {reportId && <ConversationSheet messages={report.messages} running={report.working} />}
      </header>

      {report.failed ? (
        <LoadFailure failed={report.failed} onRetry={report.refresh} />
      ) : report.loading ? (
        <p className="text-muted-foreground p-6 text-sm">Loading…</p>
      ) : (
        <GuidedSteps
          key={reportId ?? 'new'}
          report={report}
          onStart={(file) =>
            report.start(file, (id) => {
              // Reading a large report takes a while: open it only if the page is
              // still on the new report, not on one the person has opened since.
              if (window.location.pathname === '/live-reports') open(id);
              queryClient.invalidateQueries({ queryKey: REPORT_LIST_KEY });
            })
          }
        />
      )}
    </div>
  );
}

/** A report that couldn't be read: never shown as an empty one, which would offer a new upload. */
function LoadFailure({ failed, onRetry }: { failed: 'not-found' | 'error'; onRetry: () => void }) {
  if (failed === 'not-found') {
    return (
      <p className="text-muted-foreground p-6 text-sm">
        This live report doesn&apos;t exist, or it isn&apos;t yours. Open another from the list, or start a new one.
      </p>
    );
  }
  return (
    <div className="flex items-center gap-3 p-6 text-sm">
      <p className="text-destructive">The report couldn&apos;t be loaded.</p>
      <Button variant="outline" size="sm" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}

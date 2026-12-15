/** What the failure detail derives from the API: labels, filters, rates. */

import {
  DashboardFailedRun,
  DashboardFailuresResponse,
  DashboardFailureCause,
  DashboardSizeBucket,
  WorkflowRunFailureReason,
} from '@/lib/generated-api';

const REASON_LABELS: Record<WorkflowRunFailureReason, string> = {
  unhandled_exception: 'Error',
  no_heartbeat: 'Crashed or stalled',
  timeout: 'Timed out',
  dependency_timeout: 'Dependency timed out',
};

/** Runs failed before reasons were recorded carry none. */
export function reasonLabel(reason: WorkflowRunFailureReason | null): string {
  return reason ? REASON_LABELS[reason] : 'Unknown';
}

/** A cause's identity: the backend groups by exactly these two fields. */
export function causeKey(item: Pick<DashboardFailureCause, 'reason' | 'signature'>): string {
  return `${item.reason ?? ''}|${item.signature}`;
}

/** Which failed runs the table shows. `null` means any. */
export interface FailureFilter {
  workflowType: string | null;
  causeKey: string | null;
}

export const NO_FILTER: FailureFilter = { workflowType: null, causeKey: null };

export function filterFailedRuns(runs: DashboardFailedRun[], filter: FailureFilter): DashboardFailedRun[] {
  return runs.filter(
    (run) =>
      (filter.workflowType === null || run.workflow_type === filter.workflowType) &&
      (filter.causeKey === null || causeKey(run) === filter.causeKey),
  );
}

export interface WorkflowCause {
  cause: DashboardFailureCause;
  /** Failed runs in the cause of the workflow asked for, or all of them when none was. */
  count: number;
}

/**
 * The causes behind one workflow's failures, its most frequent first, counting
 * only that workflow's runs. `null` keeps every cause at its full count.
 */
export function causesForWorkflow(causes: DashboardFailureCause[], workflowType: string | null): WorkflowCause[] {
  return causes
    .map((cause) => ({
      cause,
      count: workflowType === null ? cause.count : (cause.workflow_counts[workflowType] ?? 0),
    }))
    .filter((item) => item.count > 0)
    .sort((a, b) => b.count - a.count);
}

export interface WorkflowFailures {
  workflowType: string;
  failed: number;
}

/** Every workflow with a failure in the window, the most failed first: the options of the tab's filter. */
export function workflowsWithFailures(causes: DashboardFailureCause[]): WorkflowFailures[] {
  const totals = new Map<string, number>();
  for (const cause of causes) {
    for (const [workflowType, count] of Object.entries(cause.workflow_counts)) {
      totals.set(workflowType, (totals.get(workflowType) ?? 0) + count);
    }
  }
  return [...totals.entries()]
    .map(([workflowType, failed]) => ({ workflowType, failed }))
    .sort((a, b) => b.failed - a.failed);
}

/**
 * The size breakdown for one workflow, or for every run. A workflow that did
 * not run in the window has the same buckets, all empty.
 */
export function sizeBucketsFor(data: DashboardFailuresResponse, workflowType: string | null): DashboardSizeBucket[] {
  if (workflowType === null) return data.size_buckets;
  return (
    data.size_buckets_by_workflow[workflowType] ??
    data.size_buckets.map((bucket) => ({ ...bucket, runs: 0, failed: 0 }))
  );
}

/** Share of a bucket's runs that failed, or null when nothing ran on such documents. */
export function failureRate(bucket: DashboardSizeBucket): number | null {
  return bucket.runs === 0 ? null : bucket.failed / bucket.runs;
}

/** "Figures & Tables, Abbreviations +2": the workflows a cause hit, most hit first. */
export function summarizeWorkflows(
  workflowCounts: Record<string, number>,
  names: Record<string, string>,
  shown = 2,
): string {
  const ordered = Object.entries(workflowCounts)
    .sort(([, a], [, b]) => b - a)
    .map(([slug]) => names[slug] ?? slug);
  const rest = ordered.length - shown;
  return rest > 0 ? `${ordered.slice(0, shown).join(', ')} +${rest}` : ordered.join(', ');
}

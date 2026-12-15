'use client';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { getErrorMessage } from '@/lib/api-error';
import { DashboardFailuresResponse } from '@/lib/generated-api';
import { Loader2, X } from 'lucide-react';
import { FailedRunsTable } from './failed-runs-table';
import { FailureCauses } from './failure-causes';
import {
  causeKey,
  causesForWorkflow,
  FailureFilter,
  filterFailedRuns,
  reasonLabel,
  sizeBucketsFor,
  workflowsWithFailures,
} from './failures-derive';
import { SizeBreakdown } from './size-breakdown';

// Radix Select cannot hold an empty value, so "every assessment" needs a name.
const ALL_WORKFLOWS = 'all';

/**
 * The Failures tab: why runs failed, how the failure rate moves with document
 * size, and the failed runs themselves. The assessment picked at the top
 * narrows all three.
 */
export function FailureDetail({
  data,
  isLoading,
  error,
  workflowNames,
  filter,
  onFilterChange,
}: {
  data: DashboardFailuresResponse | undefined;
  isLoading: boolean;
  error: Error | null;
  workflowNames: Record<string, string>;
  filter: FailureFilter;
  onFilterChange: (filter: FailureFilter) => void;
}) {
  if (isLoading) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }
  if (error || !data) {
    return (
      <p className="py-16 text-center text-destructive">{getErrorMessage(error, 'Could not load the failures')}</p>
    );
  }

  const workflowType = filter.workflowType;
  const causes = causesForWorkflow(data.causes, workflowType);
  const runs = filterFailedRuns(data.runs, filter);
  const selectedCause = data.causes.find((cause) => causeKey(cause) === filter.causeKey);
  const nameOf = (slug: string) => workflowNames[slug] ?? slug;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Select
          value={workflowType ?? ALL_WORKFLOWS}
          // A cause picked for one assessment may not exist in another.
          onValueChange={(value) =>
            onFilterChange({ workflowType: value === ALL_WORKFLOWS ? null : value, causeKey: null })
          }
        >
          <SelectTrigger className="w-72 bg-background" aria-label="Assessment">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL_WORKFLOWS}>All assessments ({data.total_failed.toLocaleString('en-US')})</SelectItem>
            {workflowsWithFailures(data.causes).map((item) => (
              <SelectItem key={item.workflowType} value={item.workflowType}>
                {nameOf(item.workflowType)} ({item.failed.toLocaleString('en-US')})
              </SelectItem>
            ))}
            {/* Picked from the Overview tab, an assessment can lack failures in a fresher window. */}
            {workflowType !== null && !data.causes.some((cause) => workflowType in cause.workflow_counts) && (
              <SelectItem value={workflowType}>{nameOf(workflowType)} (0)</SelectItem>
            )}
          </SelectContent>
        </Select>
        <p className="text-sm text-muted-foreground">Failed runs by assessment, in the period selected above</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Causes</CardTitle>
            <CardDescription>
              Failed runs grouped by why they failed and the first line of their message
            </CardDescription>
          </CardHeader>
          <CardContent>
            <FailureCauses
              items={causes}
              showWorkflows={workflowType === null}
              workflowNames={workflowNames}
              selectedKey={filter.causeKey}
              onSelect={(key) => onFilterChange({ ...filter, causeKey: key })}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Failure rate by document size</CardTitle>
            <CardDescription>
              {workflowType === null ? 'Every run' : `Every ${nameOf(workflowType)} run`} in the period
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SizeBreakdown buckets={sizeBucketsFor(data, workflowType)} charactersPerPage={data.characters_per_page} />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex flex-wrap items-center gap-2">
            Failed runs
            {filter.causeKey !== null && (
              <Badge variant="secondary" className="max-w-md gap-1 pr-1 font-normal">
                <span className="truncate">
                  {selectedCause ? `${reasonLabel(selectedCause.reason)}: ${selectedCause.signature}` : 'One cause'}
                </span>
                <button
                  type="button"
                  aria-label="Show every cause"
                  className="rounded-sm p-0.5 hover:bg-foreground/10"
                  onClick={() => onFilterChange({ ...filter, causeKey: null })}
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            )}
          </CardTitle>
          <CardDescription>
            {data.runs.length < data.total_failed
              ? `From the ${data.runs.length.toLocaleString('en-US')} most recent of ${data.total_failed.toLocaleString('en-US')} failed runs. `
              : ''}
            Open a run for its full message, its id and when it failed, to find it in the logs.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <FailedRunsTable runs={runs} />
        </CardContent>
      </Card>
    </div>
  );
}

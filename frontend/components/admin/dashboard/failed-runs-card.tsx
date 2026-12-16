'use client';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { getErrorMessage } from '@/lib/api-error';
import { DashboardFailureCause, getFailedRunsApiAdminDashboardFailuresRunsGet } from '@/lib/generated-api';
import { useQuery } from '@tanstack/react-query';
import { Loader2, X } from 'lucide-react';
import { FailedRunsTable } from './failed-runs-table';
import { FailureFilter, reasonLabel } from './failures-derive';

/**
 * The failed runs matching the tab's filter, newest first. Fetched per filter,
 * so a cause or assessment whose failures are all old still lists its own runs.
 */
export function FailedRunsCard({
  days,
  ignoredUserIds,
  filter,
  selectedCause,
  onClearCause,
}: {
  days: number;
  ignoredUserIds: string[];
  filter: FailureFilter;
  selectedCause: DashboardFailureCause | undefined;
  onClearCause: () => void;
}) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['admin', 'dashboard', 'failures', 'runs', days, ignoredUserIds, filter],
    queryFn: () =>
      getFailedRunsApiAdminDashboardFailuresRunsGet({
        query: {
          days,
          exclude_user_ids: ignoredUserIds,
          workflow_type: filter.workflowType,
          cause_key: filter.causeKey,
        },
      }),
  });

  return (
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
                onClick={onClearCause}
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          )}
        </CardTitle>
        <CardDescription>
          {data && data.runs.length < data.matching
            ? `The ${data.runs.length.toLocaleString('en-US')} most recent of ${data.matching.toLocaleString('en-US')}. `
            : ''}
          Open a run for its full message, its id and when it failed, to find it in the logs.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="flex justify-center py-8">
            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
          </div>
        ) : error || !data ? (
          <p className="text-sm text-destructive">{getErrorMessage(error, 'Could not load the failed runs')}</p>
        ) : (
          <FailedRunsTable runs={data.runs} />
        )}
      </CardContent>
    </Card>
  );
}

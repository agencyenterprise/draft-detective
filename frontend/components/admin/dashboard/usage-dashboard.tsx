'use client';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { getErrorMessage } from '@/lib/api-error';
import {
  DashboardIgnoredUser,
  getDashboardApiAdminDashboardGet,
  getDashboardDefaultIgnoredUsersApiAdminDashboardDefaultIgnoredUsersGet,
  getFailureDetailApiAdminDashboardFailuresGet,
} from '@/lib/generated-api';
import { useQuery } from '@tanstack/react-query';
import { format } from 'date-fns';
import { Loader2, X } from 'lucide-react';
import { useState } from 'react';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ChatUsage } from './chat-usage';
import { FailureDetail } from './failure-detail';
import { FailureFilter, NO_FILTER } from './failures-derive';
import { IgnoredUsersSelect } from './ignored-users-select';
import { formatCacheWindow, toDate } from './format';
import { OverviewTab } from './overview-tab';
import { TopUsersTable } from './top-users-table';

const RANGES = [
  { days: 7, label: '7 days' },
  { days: 30, label: '30 days' },
  { days: 90, label: '90 days' },
  { days: 365, label: '12 months' },
] as const;

const DEFAULT_DAYS = 30;
const TABS_ID = 'dashboard-tabs';

type DashboardTab = 'overview' | 'failures' | 'users' | 'chat';

export function UsageDashboard() {
  const [days, setDays] = useState<number>(DEFAULT_DAYS);
  const [tab, setTab] = useState<DashboardTab>('overview');
  const [failureFilter, setFailureFilter] = useState<FailureFilter>(NO_FILTER);

  // Who the figures leave out. The backend names the default (the account the
  // e2e evals run as); until an admin touches the selection, that is what is
  // sent, so the first figures shown already exclude it. Once touched, the
  // admin's choice stands for the rest of the visit, an empty list included.
  const [ignoredOverride, setIgnoredOverride] = useState<DashboardIgnoredUser[] | null>(null);
  const {
    data: defaultIgnoredUsers,
    isPending: isResolvingDefaults,
    error: defaultsError,
  } = useQuery({
    queryKey: ['admin', 'dashboard', 'default-ignored-users'],
    queryFn: () => getDashboardDefaultIgnoredUsersApiAdminDashboardDefaultIgnoredUsersGet(),
  });
  const ignoredUsers = ignoredOverride ?? defaultIgnoredUsers ?? [];
  const ignoredUserIds = [...new Set(ignoredUsers.map((user) => user.user_id))].sort();

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ['admin', 'dashboard', days, ignoredUserIds],
    queryFn: () => getDashboardApiAdminDashboardGet({ query: { days, exclude_user_ids: ignoredUserIds } }),
    // Wait for the default ignore list rather than show unfiltered figures
    // for a moment and then replace them. A failed lookup falls back to
    // ignoring nobody, and says so below.
    enabled: !isResolvingDefaults,
  });

  const failures = useQuery({
    queryKey: ['admin', 'dashboard', 'failures', days, ignoredUserIds],
    queryFn: () => getFailureDetailApiAdminDashboardFailuresGet({ query: { days, exclude_user_ids: ignoredUserIds } }),
    enabled: !isResolvingDefaults,
  });

  const workflowNames = Object.fromEntries((data?.workflows ?? []).map((workflow) => [workflow.type, workflow.name]));

  const changeDays = (value: number) => {
    setDays(value);
    // A cause picked in one window may not exist in another; the assessment still does.
    setFailureFilter((filter) => ({ ...filter, causeKey: null }));
  };

  const showFailedRuns = (workflowType: string, causeKey: string | null) => {
    setFailureFilter({ workflowType, causeKey });
    setTab('failures');
    document.getElementById(TABS_ID)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const rangeLabel = RANGES.find((range) => range.days === days)?.label ?? `${days} days`;
  const comparisonLabel = `previous ${rangeLabel}`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-foreground">Usage</h1>
          <p className="text-sm text-muted-foreground">How Draft Detective is being used over the last {rangeLabel}</p>
          {ignoredUsers.length > 0 && (
            <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
              Leaving out
              {ignoredUsers.map((user) => (
                <Badge key={user.user_id} variant="secondary" className="gap-1 pr-1 font-normal">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span>{user.name}</span>
                    </TooltipTrigger>
                    <TooltipContent>{user.email}</TooltipContent>
                  </Tooltip>
                  <button
                    type="button"
                    aria-label={`Count ${user.name} again`}
                    className="rounded-sm p-0.5 hover:bg-foreground/10"
                    onClick={() => setIgnoredOverride(ignoredUsers.filter((other) => other.user_id !== user.user_id))}
                  >
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            </p>
          )}
          {defaultsError && (
            <p className="mt-1 text-xs text-destructive">
              Could not load the default ignore list, so these figures count everyone.
            </p>
          )}
          {data && (
            <p className="mt-0.5 text-xs text-muted-foreground">
              As of {format(toDate(data.period_end), 'MMM d, HH:mm')} · figures refresh at most every{' '}
              <Tooltip>
                <TooltipTrigger asChild>
                  <span tabIndex={0} className="cursor-help underline decoration-dotted underline-offset-2">
                    {formatCacheWindow(data.cache_ttl_seconds)}
                  </span>
                </TooltipTrigger>
                <TooltipContent className="max-w-xs">
                  These figures are aggregated across every project and run, so they are computed at most once every{' '}
                  {formatCacheWindow(data.cache_ttl_seconds)} and served from a cache in between. A run that finished
                  moments ago can take that long to show up here.
                </TooltipContent>
              </Tooltip>
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          {isFetching && <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />}
          <IgnoredUsersSelect value={ignoredUsers} onChange={setIgnoredOverride} />
          <ToggleGroup
            type="single"
            value={String(days)}
            onValueChange={(value) => value && changeDays(Number(value))}
            variant="outline"
            size="sm"
            className="bg-background shadow-xs"
          >
            {RANGES.map((range) => (
              <ToggleGroupItem key={range.days} value={String(range.days)} className="cursor-pointer px-3 text-xs">
                {range.label}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </div>
      </div>

      {isLoading || isResolvingDefaults ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      ) : error ? (
        <div className="py-16 text-center">
          <p className="text-destructive">{getErrorMessage(error, 'Could not load the dashboard')}</p>
          <Button variant="outline" className="mt-4" onClick={() => refetch()}>
            Retry
          </Button>
        </div>
      ) : data ? (
        <Tabs
          value={tab}
          onValueChange={(value) => setTab(value as DashboardTab)}
          id={TABS_ID}
          className="scroll-mt-4 gap-4"
        >
          <TabsList>
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="failures">
              Failures
              {failures.data && failures.data.total_failed > 0 && (
                <Badge variant="secondary" className="px-1.5 py-0 tabular-nums">
                  {failures.data.total_failed.toLocaleString('en-US')}
                </Badge>
              )}
            </TabsTrigger>
            <TabsTrigger value="users">Users</TabsTrigger>
            <TabsTrigger value="chat">Chat (Word &amp; Teams)</TabsTrigger>
          </TabsList>

          <TabsContent value="overview">
            <OverviewTab
              data={data}
              rangeLabel={rangeLabel}
              comparisonLabel={comparisonLabel}
              causes={failures.data?.causes}
              onShowRuns={showFailedRuns}
            />
          </TabsContent>

          <TabsContent value="failures">
            <FailureDetail
              days={days}
              ignoredUserIds={ignoredUserIds}
              data={failures.data}
              isLoading={failures.isLoading}
              error={failures.error}
              workflowNames={workflowNames}
              filter={failureFilter}
              onFilterChange={setFailureFilter}
            />
          </TabsContent>

          <TabsContent value="users">
            <Card>
              <CardHeader>
                <CardTitle>Active users</CardTitle>
                <CardDescription>
                  People who created a project, uploaded a file, ran an assessment, chatted on the web or in the Word
                  add-in, or used Draft Detective through MCP in this period, most assessments first. Assessments and
                  projects include those started through MCP.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <TopUsersTable users={data.top_users} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="chat">
            <Card>
              <CardHeader>
                <CardTitle>Chat</CardTitle>
                <CardDescription>
                  Messages people sent to Draft Detective on the web app&apos;s chat, in the Word add-in and in Teams.
                  Teams knows a sender only by their display name, so its messages and people include anyone left out
                  above.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <ChatUsage
                  surfaces={data.chat_surfaces}
                  activity={data.chat_activity}
                  granularity={data.granularity}
                  comparisonLabel={comparisonLabel}
                />
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      ) : null}
    </div>
  );
}

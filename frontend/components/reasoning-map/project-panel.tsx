'use client';

import { Rail, RailToggle, useRailState } from '@/components/results/panes';
import { useProjectView } from '@/components/results/project-view-context';
import { TabError, TabLoading } from '@/components/results/tab-status';
import { Button } from '@/components/ui/button';
import { WorkflowRunCost } from '@/components/workflows/workflow-run-cost';
import { getErrorMessage } from '@/lib/api-error';
import { generateReasoningMap, type MapDetail } from '@/lib/generated-api';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, FlaskConical, Loader2, Network, RefreshCw, Square } from 'lucide-react';
import { redirect, useSearchParams } from 'next/navigation';
import { useMemo, useState } from 'react';
import { GraphLinkProvider, scrollToGraph, type GraphFocus } from './graph-link';
import { MapConversationSheet } from './map-conversation';
import { MapFailure } from './map-failure';
import { MapView } from './map-view';
import { ProjectVersions } from './project-versions';
import { activeMap, cancelMap, mapProgress, mapsKey, useMapDetail, useMaps, useUnfinishedMapCost } from './queries';
import { ReferencesProvider } from './reference-pill';
import { planCatalog } from './references';
import { useMapAccess } from './use-map-access';

export function ReasoningMapPanel() {
  const { overview } = useProjectView();
  const requested = useSearchParams().get('run');
  const { canOpenMap, isPending, error } = useMapAccess();

  if (isPending) return <TabLoading label="Checking access…" />;
  if (error) return <TabError what="your profile" error={error} />;
  if (!canOpenMap) return redirect(`/projects/${overview.project.id}`);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        role="note"
        className="flex shrink-0 items-center gap-2 border-b bg-blue-50 px-3 py-2 text-xs dark:bg-blue-950/30"
      >
        <FlaskConical className="size-4 shrink-0 text-blue-700 dark:text-blue-400" />
        Reasoning Map is an alpha feature. Only administrators and users with Alpha features turned on see this tab.
      </div>
      <ProjectMap key={[overview.project.id, overview.revision, requested].join('/')} initial={requested} />
    </div>
  );
}

function ProjectMap({ initial }: { initial: string | null }) {
  const { overview, readOnly } = useProjectView();
  const {
    project: { id: projectId },
    revision,
  } = overview;
  const processed =
    overview.workflow_runs?.find((item) => item.run.type === 'document_processing')?.run.status === 'completed';
  const rail = useRailState();
  const { canReadConversation } = useMapAccess();
  const [selected, setSelected] = useState(initial);
  const client = useQueryClient();
  const history = useMaps(projectId, revision);
  const rows = history.data ?? [];
  const versions = rows.filter((item) => item.ready);
  const active = rows.find(activeMap);
  const lastAttempt = rows[0];
  const displayed = selected ? rows.find((item) => item.run.id === selected) : (versions[0] ?? lastAttempt);
  const chosen = displayed?.ready ? displayed : undefined;
  const failed = displayed?.run.status === 'failed' ? displayed : undefined;
  const detail = useMapDetail(projectId, revision, chosen?.run.id);
  // Keep the price tied to the version being read, even during regeneration.
  const { data: runningCost } = useUnfinishedMapCost(chosen ? undefined : displayed);
  const action = useMutation({
    mutationFn: async (stopId?: string) => {
      if (stopId) await cancelMap(stopId);
      else {
        await generateReasoningMap({
          path: { project_id: projectId },
          body: { revision, regenerate: versions.length > 0 },
        });
        setSelected(null);
      }
    },
    onSettled: () => client.invalidateQueries({ queryKey: [...mapsKey(projectId), revision], exact: true }),
  });

  if (history.error) return <TabError what="map versions" error={history.error} />;
  if (history.isLoading) return <TabLoading label="Loading map versions…" />;

  const canGenerate = !readOnly && !active;
  const progress = active && mapProgress(active);
  return (
    <div className="flex min-h-0 flex-1">
      <Rail state={rail} label="Versions">
        <ProjectVersions
          versions={versions}
          failures={rows.filter((item) => item.run.status === 'failed')}
          selectedId={displayed?.run.id}
          onSelect={(id) => {
            setSelected(id);
            rail.close();
          }}
        />
      </Rail>
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-10 shrink-0 flex-wrap items-center gap-2 border-b px-2 py-1.5">
          <RailToggle state={rail} label="Versions" />
          <span className="min-w-0 truncate text-xs text-muted-foreground">
            {chosen ? `Version ${versions.length - versions.indexOf(chosen)}` : failed ? 'Failed run' : 'Reasoning Map'}
          </span>
          <WorkflowRunCost
            key={displayed?.run.id}
            cost={chosen ? detail.data?.cost : runningCost}
            className="shrink-0 text-xs text-muted-foreground"
          />
          <div className="ml-auto flex shrink-0 items-center gap-1.5">
            {canReadConversation && displayed && (
              <MapConversationSheet key={displayed.run.id} item={displayed} projectId={projectId} revision={revision} />
            )}
            {canGenerate && versions.length > 0 && (
              <Button
                size="xs"
                variant="outline"
                disabled={!processed || action.isPending}
                onClick={() => action.mutate(undefined)}
              >
                <RefreshCw className={action.isPending ? 'size-3 animate-spin' : 'size-3'} />
                Regenerate map
              </Button>
            )}
            {!readOnly && active && (
              <Button
                size="xs"
                variant="outline"
                disabled={action.isPending}
                onClick={() => action.mutate(active.run.id)}
              >
                <Square className="size-3" /> Stop
              </Button>
            )}
          </div>
        </header>
        {action.error && (
          <p role="alert" className="border-b px-4 py-2 text-xs text-destructive">
            {getErrorMessage(action.error, 'Could not update the map.')}
          </p>
        )}
        {chosen && lastAttempt?.run.status === 'failed' && (
          <div
            role="alert"
            className="flex items-center gap-2 border-b bg-destructive/5 px-4 py-2 text-xs text-destructive"
          >
            <AlertTriangle className="size-4 shrink-0" />
            <span className="wrap-anywhere">
              <strong>Latest run failed.</strong> {lastAttempt.run.failure_message}
            </span>
            <Button variant="link" size="xs" className="ml-auto" onClick={() => setSelected(lastAttempt.run.id)}>
              View failed run
            </Button>
          </div>
        )}
        {lastAttempt?.run.status === 'cancelled' && !failed && (
          <p role="status" className="border-b px-4 py-2 text-xs text-muted-foreground">
            The last run was stopped.
          </p>
        )}
        {active && progress && (chosen || failed) && (
          <div role="status" className="flex items-center gap-2 border-b px-4 py-2 text-xs text-muted-foreground">
            <Loader2 className="size-3.5 animate-spin" /> {progress}
            <Button variant="link" size="xs" className="ml-auto" onClick={() => setSelected(active.run.id)}>
              View running map
            </Button>
          </div>
        )}
        {chosen ? (
          detail.error ? (
            <TabError what="this version" error={detail.error} />
          ) : detail.data ? (
            <Result key={chosen.run.id} detail={detail.data} />
          ) : (
            <TabLoading label="Loading map…" />
          )
        ) : progress && !failed ? (
          <TabLoading label={progress} />
        ) : (
          <div className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-8">
            <div className="max-w-sm space-y-2 text-center">
              {failed ? (
                <MapFailure item={failed} />
              ) : (
                <>
                  <Network className="mx-auto size-7 text-muted-foreground" />
                  <p className="text-sm font-medium">
                    {selected ? 'This version is unavailable' : 'No map for this revision yet'}
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {versions.length
                      ? 'Choose another version from the sidebar.'
                      : !processed
                        ? 'Mapping is available once the main document has been processed.'
                        : 'Trace recommendations back to the claims, facts and data behind them. Each claim and recommendation is checked against the document.'}
                  </p>
                </>
              )}
              {canGenerate && !versions.length && (
                <Button
                  size="sm"
                  className="mt-2"
                  disabled={!processed || action.isPending}
                  onClick={() => action.mutate(undefined)}
                >
                  {action.isPending && <Loader2 className="animate-spin" />}
                  {lastAttempt ? 'Retry mapping' : 'Generate reasoning map'}
                </Button>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

function Result({ detail }: { detail: MapDetail }) {
  const { result } = detail;
  const [focus, setFocus] = useState<GraphFocus | null>(null);
  const json = JSON.stringify(result.document_map, null, 2);
  const refs = useMemo(
    () => ({ items: planCatalog(result.markdown), briefSources: {}, addendumSources: {} }),
    [result.markdown],
  );
  const open = (id: string) => {
    setFocus((prev) => ({ id, seq: (prev?.seq ?? 0) + 1 }));
    scrollToGraph();
  };
  return (
    <ReferencesProvider value={refs}>
      <GraphLinkProvider value={{ focus, open }}>
        <MapView projectLayout markdown={result.markdown} json={json} />
      </GraphLinkProvider>
    </ReferencesProvider>
  );
}

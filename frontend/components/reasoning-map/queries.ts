import {
  cancelWorkflowRunEndpointApiWorkflowRunsWorkflowRunIdCancelPost,
  getWorkflowStateApiWorkflowsWorkflowRunIdGet,
  listReasoningMaps,
  readReasoningMap,
  type MapRun,
} from '@/lib/generated-api';
import { useQuery } from '@tanstack/react-query';

export const mapsKey = (projectId: string) => ['reasoning-maps', projectId] as const;

export function activeMap(item: MapRun) {
  return ['pending', 'running'].includes(item.run.status);
}

export function mapProgress(item: MapRun) {
  if (item.run.status === 'pending') return 'Waiting to start…';
  if (!item.total) return 'Drafting the reasoning map…';
  if (item.checked < item.total) return `Checking the map · ${item.checked} of ${item.total} checks complete`;
  return 'Reviewing findings and validating the final map…';
}

export function useMaps(projectId: string, revision: number, enabled = true) {
  return useQuery({
    queryKey: [...mapsKey(projectId), revision],
    queryFn: () => listReasoningMaps({ path: { project_id: projectId }, query: { revision } }),
    enabled,
    // Another tab or Live Reports may have started a run since the last visit.
    staleTime: 0,
    refetchInterval: (query) => (query.state.data?.some(activeMap) ? 2500 : false),
  });
}

export function useMapDetail(projectId: string, revision: number, runId?: string) {
  return useQuery({
    queryKey: [...mapsKey(projectId), revision, runId],
    queryFn: () => readReasoningMap({ path: { project_id: projectId, run_id: runId! }, query: { revision } }),
    enabled: Boolean(runId),
    staleTime: Infinity,
  });
}

// Before a checked result exists, only the workflow endpoint has the cost.
export function useUnfinishedMapCost(item?: MapRun) {
  const runId = item?.run.id;
  return useQuery({
    queryKey: ['reasoning-map-cost', runId, item?.run.status],
    enabled: !!runId,
    queryFn: async () => {
      const { cost } = await getWorkflowStateApiWorkflowsWorkflowRunIdGet({
        path: { workflow_run_id: runId! },
        query: { include_state: false, include_messages: false },
      });
      return cost ?? null;
    },
    refetchInterval: item && activeMap(item) ? 5000 : false,
  });
}

export function cancelMap(runId: string) {
  return cancelWorkflowRunEndpointApiWorkflowRunsWorkflowRunIdCancelPost({ path: { workflow_run_id: runId } });
}

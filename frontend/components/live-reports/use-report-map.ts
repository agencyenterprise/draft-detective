import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getLiveReportMap,
  requestLiveReportMap,
  type ReportMapRequest,
  type MapDetail,
  type ReportMap,
} from '@/lib/generated-api';
import { activeMap, cancelMap, mapsKey, useMapDetail, useMaps } from '@/components/reasoning-map/queries';
import { type RunFile, FILE_OF } from './live-report-state';

/** Before approval the preview lives only on the workflow. Use its selection time,
 * since the reused run can be older than the intake. */
export function withMap(files: RunFile[], chosen?: ReportMap | null, detail?: MapDetail): RunFile[] {
  const intake = files.find((f) => f.name === FILE_OF.intake);
  if (!intake) return files;
  if (!chosen || chosen.intake_time !== intake.modified_at) return [intake];
  if (chosen.approved) return files;
  if (!detail) return [intake];
  return [
    intake,
    { name: 'reasoning-map.md', content: detail.result.markdown, modified_at: chosen.intake_time },
    { name: 'reasoning-map.json', content: JSON.stringify(detail.result.document_map) },
  ];
}

export function useReportMap(id: string | null, files: RunFile[]) {
  const client = useQueryClient();
  const project = id ?? '';
  const intake = files.find((f) => f.name === FILE_OF.intake)?.modified_at;
  const selection = useQuery({
    queryKey: ['live-report', id, 'map', intake],
    enabled: !!id && !!intake,
    queryFn: () => getLiveReportMap({ path: { project_id: project } }),
  });
  const chosen = selection.data?.intake_time === intake ? selection.data : null;
  const revision = chosen?.revision ?? 1;
  const history = useMaps(project, revision, !!chosen);
  const item = history.data?.find((m) => m.run.id === chosen?.run_id);
  const detail = useMapDetail(project, revision, item?.ready ? item.run.id : undefined);
  const request = useMutation({
    mutationFn: ({ project, body }: { project: string; body: ReportMapRequest }) =>
      requestLiveReportMap({ path: { project_id: project }, body }),
    onSuccess: async (data, { project, body }) => {
      client.setQueryData(['live-report', project, 'map', body.intake_time], data);
      await client.invalidateQueries({ queryKey: [...mapsKey(project), data.revision], exact: true });
    },
    onSettled: (_, __, { project }) => client.invalidateQueries({ queryKey: ['live-report', project] }),
  });
  const relevant = request.variables?.project === project && request.variables.body.intake_time === intake;
  const running = !!chosen && !!item && activeMap(item);
  const loading = !!id && !!intake && (selection.isPending || (!!chosen && history.isPending));
  return {
    chosen,
    item,
    detail: detail.data,
    running,
    loading,
    pending: request.isPending && relevant,
    error: selection.error ?? (chosen ? (history.error ?? detail.error) : null),
    requestError: relevant ? request.error : null,
    request: (answers: Record<string, string> = {}, correction = '') => {
      if (intake)
        request.mutate({ project, body: { intake_time: intake, current_id: chosen?.run_id, correction, answers } });
    },
    files: withMap(files, chosen, detail.data),
    async stop() {
      if (!chosen) return;
      await cancelMap(chosen.run_id);
      await client.invalidateQueries({ queryKey: mapsKey(project) });
    },
    async refresh() {
      await client.invalidateQueries({ queryKey: mapsKey(project) });
    },
  };
}

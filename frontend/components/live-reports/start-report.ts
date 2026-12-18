/**
 * Starting a live report from a document. A live report is a project of kind
 * `live_report` (which the project list leaves out): the report is uploaded to it and
 * read like any project's document, so the original is kept and its images are
 * extracted. The live report's conversation opens from the project, and its first
 * turn reads the report from there.
 */

import {
  createProjectEndpointApiProjectsPost,
  deleteProjectEndpointApiProjectProjectIdDelete,
  FileRole,
  getWorkflowStateApiWorkflowsWorkflowRunIdGet,
  ProjectKind,
  startMultipleWorkflowsApiWorkflowsStartMultiplePost,
  WorkflowRunStatus,
  WorkflowRunType,
} from '@/lib/generated-api';
import { uploadSingleFile } from '@/lib/hooks/upload';

/** How often the page asks whether the report has been read, and for how long. */
export const READ_POLL_MS = 2_000;
export const READ_TIMEOUT_MS = 10 * 60_000;

/** What the page shows while the report starts. */
export type StartStage = { label: string };

/** A started live report, and whether its report was read in time to send the first turn. */
export type Started = { id: string; read: boolean };

/** Reading took longer than the page waits; the run goes on. */
export class ReadTimeout extends Error {}

/** Where a live report's document stands in its project (`GET /api/live-reports/{id}/document`). */
export type ReadState = 'missing' | 'reading' | 'failed' | 'ready';

/**
 * What a live report whose start didn't finish offers: wait while its report is
 * read, start once it's read, or delete it when the report never arrived or
 * couldn't be read. Not known yet counts as reading.
 */
export function stalledAction(state: ReadState | null): 'wait' | 'start' | 'delete' {
  if (state === 'ready') return 'start';
  if (state === 'missing' || state === 'failed') return 'delete';
  return 'wait';
}

/**
 * Creates a live report (its project), uploads `file` to it and waits until it has
 * been read; returns the live report's id. A failure on the way deletes the project.
 * A start the page doesn't finish (a closed tab) leaves the live report listed, to
 * start once its report is read. When reading takes longer than the page waits, the
 * live report is kept, unread, the same way.
 */
export async function startReport(file: File, onStage: (stage: StartStage) => void): Promise<Started> {
  onStage({ label: 'Uploading the report…' });
  const { project } = await createProjectEndpointApiProjectsPost({
    body: { title: file.name, kind: ProjectKind.LiveReport },
  });
  try {
    await uploadSingleFile(file, {
      projectId: project.id,
      fileRole: FileRole.Main,
      onProgress: (progress) => onStage({ label: `Uploading the report… ${progress.progress_percent}%` }),
    });
    onStage({ label: 'Reading the report…' });
    const started = await startMultipleWorkflowsApiWorkflowsStartMultiplePost({
      body: { project_id: project.id, workflow_types: [WorkflowRunType.DocumentProcessing] },
    });
    await waitUntilRead(started.workflow_run_ids[0], file.name);
    return { id: project.id, read: true };
  } catch (caught) {
    // A slow read is still running: keep the live report, which offers Start once it's read.
    if (caught instanceof ReadTimeout) return { id: project.id, read: false };
    await deleteProjectEndpointApiProjectProjectIdDelete({ path: { project_id: project.id } }).catch(() => {
      // The start's own error is the one to show; a live report left behind stays listed.
    });
    throw caught;
  }
}

/**
 * Waits for the run that reads the report; throws if it fails, stops or takes too
 * long. A poll that fails (a dropped connection, a deploy) asks again: only the run
 * itself says the report couldn't be read.
 */
export async function waitUntilRead(runId: string | undefined, name: string): Promise<void> {
  if (!runId) throw new Error(`"${name}" couldn't be read: its processing didn't start.`);
  const deadline = Date.now() + READ_TIMEOUT_MS;
  for (;;) {
    const status = await runStatus(runId).catch(() => null);
    if (status === WorkflowRunStatus.Completed) return;
    if (status === WorkflowRunStatus.Failed || status === WorkflowRunStatus.Cancelled) {
      throw new Error(`"${name}" couldn't be read. Check that it's a PDF or DOCX that opens, then try again.`);
    }
    if (Date.now() > deadline) throw new ReadTimeout(`Reading "${name}" is taking a while.`);
    await new Promise((resolve) => setTimeout(resolve, READ_POLL_MS));
  }
}

async function runStatus(runId: string): Promise<WorkflowRunStatus> {
  const { run } = await getWorkflowStateApiWorkflowsWorkflowRunIdGet({
    path: { workflow_run_id: runId },
    query: { include_state: false, include_messages: false },
  });
  return run.status;
}

/**
 * Starting a live report from a document: the report goes into a project of its own
 * (kind `live_report`, which the project list leaves out), is read there like any
 * project's document, so the original is kept and its images are extracted, and
 * the live report's thread points at that project. Its first turn reads the
 * document from the project.
 */

import {
  createProjectEndpointApiProjectsPost,
  createThreadApiChatThreadsPost,
  deleteProjectEndpointApiProjectProjectIdDelete,
  deleteThreadApiChatThreadsThreadIdDelete,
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
 * Uploads `file` into a new live report's project, waits until it has been read,
 * and returns the live report's id. When reading takes longer than the page waits,
 * the live report is kept, unread, to start once it's read. It is created first, right after
 * its project: a start the page doesn't finish (a closed tab) leaves a live report
 * the person can see and start again, never a hidden project. A failure on the way
 * deletes the live report, and its project with it.
 */
export async function startReport(file: File, onStage: (stage: StartStage) => void): Promise<Started> {
  onStage({ label: 'Uploading the report…' });
  const { project } = await createProjectEndpointApiProjectsPost({
    body: { title: file.name, kind: ProjectKind.LiveReport },
  });
  let threadId: string | null = null;
  try {
    const thread = await createThreadApiChatThreadsPost({
      body: { kind: 'live_report', title: file.name, project_id: project.id },
    });
    threadId = thread.id;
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
    return { id: thread.id, read: true };
  } catch (caught) {
    // A slow read is still running: keep the live report, which offers Start once it's read.
    if (caught instanceof ReadTimeout && threadId) return { id: threadId, read: false };
    await discard(project.id, threadId);
    throw caught;
  }
}

/** Deletes a start that failed: the live report, which takes its project, or the project alone. */
async function discard(projectId: string, threadId: string | null): Promise<void> {
  try {
    if (threadId) await deleteThreadApiChatThreadsThreadIdDelete({ path: { thread_id: threadId } });
    else await deleteProjectEndpointApiProjectProjectIdDelete({ path: { project_id: projectId } });
  } catch {
    // The start's own error is the one to show; a live report left behind stays listed.
  }
}

/** Waits for the run that reads the report; throws if it fails, stops or takes too long. */
export async function waitUntilRead(runId: string | undefined, name: string): Promise<void> {
  if (!runId) throw new Error(`"${name}" couldn't be read: its processing didn't start.`);
  const deadline = Date.now() + READ_TIMEOUT_MS;
  for (;;) {
    const { run } = await getWorkflowStateApiWorkflowsWorkflowRunIdGet({
      path: { workflow_run_id: runId },
      query: { include_state: false, include_messages: false },
    });
    if (run.status === WorkflowRunStatus.Completed) return;
    if (run.status === WorkflowRunStatus.Failed || run.status === WorkflowRunStatus.Cancelled) {
      throw new Error(`"${name}" couldn't be read. Check that it's a PDF or DOCX that opens, then try again.`);
    }
    if (Date.now() > deadline) throw new ReadTimeout(`Reading "${name}" is taking a while.`);
    await new Promise((resolve) => setTimeout(resolve, READ_POLL_MS));
  }
}

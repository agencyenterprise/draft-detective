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

/**
 * Uploads `file` into a new live report's project, waits until it has been read,
 * and returns the live report's id. The live report is created first, right after
 * its project: a start the page doesn't finish (a closed tab) leaves a live report
 * the person can see and start again, never a hidden project. A failure on the way
 * deletes the live report, and its project with it.
 */
export async function startReport(file: File, onStage: (stage: StartStage) => void): Promise<string> {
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
    return thread.id;
  } catch (caught) {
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
    if (Date.now() > deadline) throw new Error(`Reading "${name}" is taking too long. Try again later.`);
    await new Promise((resolve) => setTimeout(resolve, READ_POLL_MS));
  }
}

import { WorkflowRunType } from '@/lib/generated-api';

/**
 * Review Assistant and Reasoning Map have their own project tabs and start actions.
 */
export function isAssessmentRun(type: WorkflowRunType): boolean {
  return type !== WorkflowRunType.ReviewAssistant && type !== WorkflowRunType.ReasoningMap;
}

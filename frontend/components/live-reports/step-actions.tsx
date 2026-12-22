'use client';

import { Button } from '@/components/ui/button';
import { useQueryClient } from '@tanstack/react-query';
import { Check, Square } from 'lucide-react';
import { useRouter } from 'next/navigation';
import {
  BRIEF_APPROVED,
  finishOutputsMessage,
  MESSAGES,
  outputNames,
  SEARCH_DISCLOSURE,
  type Outputs,
  type Step,
} from './live-report-state';
import { REPORT_LIST_KEY } from './report-picker';
import { outputsAction } from './run-step';
import { stalledAction } from './start-report';
import { RefineBox, Working } from './step-parts';
import type { LiveReport } from './use-live-report';

/** What the agent is doing, by step and by the last message the buttons sent. */
function workingLabel(step: Step, lastSent: string | undefined, researchDone: boolean): string {
  if (step === 'upload') return 'Reading the report and writing the intake…';
  if (step === 'intake') {
    return lastSent === MESSAGES.start ? 'Writing the intake…' : 'Updating the intake…';
  }
  if (step === 'map') {
    if (lastSent === MESSAGES.approveMap) return 'Writing the research plan…';
    return 'Updating the reasoning map…';
  }
  if (step === 'research') {
    return researchDone
      ? 'All items researched. Writing the brief…'
      : 'Researching. The brief follows once every item is done…';
  }
  if (step === 'brief') return lastSent?.startsWith(BRIEF_APPROVED) ? 'Writing the outputs…' : 'Updating the brief…';
  return 'Updating…';
}

interface StepActionsProps {
  report: LiveReport;
  /** Approves the intake with the person's answers to its questions. */
  onApproveIntake: () => void;
  /** Approves the brief with the person's answers and output choice; absent while no output is chosen. */
  onApproveBrief?: () => void;
  /** The outputs chosen on the brief. */
  outputs: Outputs;
}

/** The brief's approve button, naming what it will have written. */
function approveBriefLabel({ addendum, changePlan }: Outputs): string {
  if (addendum && changePlan) return 'Approve the brief and write the addendum and change plan';
  if (addendum) return 'Approve the brief and write the addendum';
  if (changePlan) return 'Approve the brief and write the change plan';
  return 'Choose the addendum, the change plan or both';
}

/** The action bar under the current step: its buttons, the refine box, and what the agent is doing. */
export function StepActions({ report, onApproveIntake, onApproveBrief, outputs }: StepActionsProps) {
  const { step, working } = report;
  const { lastSent, researchDone } = report;
  const items = report.research.length;
  // Back on the plan after research began: the plan was changed, and consent was given.
  const revised = step === 'plan' && report.files.some((f) => f.name.startsWith('research/'));
  return (
    <footer className="bg-background border-t">
      {/* Aligned with the reading column above. */}
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-2 px-6 py-3">
        {report.error && <p className="text-destructive text-sm">{report.error}</p>}
        {/* The button sends the person's consent to web search, so it says what that means. */}
        {step === 'plan' && !revised && (
          <p className="text-muted-foreground text-xs leading-relaxed">{SEARCH_DISCLOSURE}</p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {step === 'upload' &&
            !working &&
            (report.conversation.length ? (
              <Button onClick={() => report.send(MESSAGES.retryIntake)}>Try again</Button>
            ) : (
              <StalledStart report={report} />
            ))}
          {step === 'research' && !working && (
            <Button onClick={() => report.send(MESSAGES.resumeResearch)}>Resume the research</Button>
          )}
          {step === 'intake' && (
            <Button disabled={working} onClick={onApproveIntake}>
              Approve and continue
            </Button>
          )}
          {step === 'map' &&
            (report.map.detail ? (
              <Button disabled={working} onClick={() => report.send(MESSAGES.approveMap)}>
                Approve the map and continue
              </Button>
            ) : (
              !working && !report.map.item?.ready && <Button onClick={() => report.map.request()}>Retry mapping</Button>
            ))}
          {step === 'plan' &&
            (revised ? (
              <Button disabled={working} onClick={() => report.send(MESSAGES.approveRevisedPlan)}>
                Approve the revised plan and continue the research
              </Button>
            ) : (
              <Button disabled={working} onClick={() => report.send(MESSAGES.approvePlan)}>
                Consent and start the research{items ? ` (${items} items)` : ''}
              </Button>
            ))}
          {step === 'brief' && (
            <Button disabled={working || !onApproveBrief} onClick={onApproveBrief}>
              {approveBriefLabel(outputs)}
            </Button>
          )}
          {step === 'outputs' && <OutputsActions report={report} />}
          {/* On Upload, a reply to the agent's question (an undated report, say); a start that
              didn't finish has no conversation to reply in yet. */}
          {(step !== 'map' || !!report.map.detail) &&
            (step !== 'research' || !working) &&
            (step !== 'upload' || report.conversation.length > 0) && (
              <RefineBox
                step={step === 'research' ? 'plan' : step}
                disabled={working}
                onSend={step === 'map' ? (message) => report.map.request({}, message) : report.send}
              />
            )}
          {working && (
            // What the agent is doing, and the way to stop it, together on the right.
            <div className="bg-muted/60 ml-auto flex items-center gap-3 rounded-full py-1 pr-1 pl-3">
              <Working
                label={
                  report.map.pending
                    ? 'Requesting map…'
                    : report.map.running
                      ? 'Mapping and checking…'
                      : workingLabel(step, lastSent, researchDone)
                }
              />
              <Button
                variant="outline"
                size="sm"
                className="hover:border-destructive/40 hover:text-destructive h-7 rounded-full"
                disabled={report.map.pending}
                onClick={report.stop}
              >
                <Square className="size-2.5 fill-current" /> Stop
              </Button>
            </div>
          )}
        </div>
      </div>
    </footer>
  );
}

/** The Outputs step's action: see ``outputsAction``. */
function OutputsActions({ report }: { report: LiveReport }) {
  const { working, missing } = report;
  const action = outputsAction(report.lastSent, missing, working);
  if (action === 'approved') {
    return (
      <span className="inline-flex items-center gap-2 py-2 text-sm font-medium text-emerald-800">
        <Check className="size-4" /> Approved
      </span>
    );
  }
  if (action === 'finish') {
    return <Button onClick={() => report.send(finishOutputsMessage(missing))}>Write {outputNames(missing)}</Button>;
  }
  return (
    <Button disabled={working} onClick={() => report.send(MESSAGES.approveOutputs)}>
      Approve
    </Button>
  );
}

/**
 * A start the page didn't finish, its report in the project and nothing sent: start
 * it once the report is read, or delete it when the report never arrived or couldn't
 * be read. Nothing while it's being read.
 */
function StalledStart({ report }: { report: LiveReport }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const action = stalledAction(report.readState);
  if (action === 'start') return <Button onClick={() => report.send(MESSAGES.start)}>Start</Button>;
  if (action === 'wait') return null;
  return (
    <Button
      variant="destructive"
      onClick={async () => {
        if (!(await report.remove())) return;
        await queryClient.invalidateQueries({ queryKey: REPORT_LIST_KEY });
        router.push('/live-reports');
      }}
    >
      Delete this live report
    </Button>
  );
}

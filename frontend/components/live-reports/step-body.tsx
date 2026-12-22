'use client';

import { Button } from '@/components/ui/button';
import { FileText, FileUp } from 'lucide-react';
import { useState } from 'react';
import {
  FILE_OF,
  fileAnchor,
  fileContent,
  outputNames,
  OUTPUT_FILES,
  type FileLink,
  type Step,
} from './live-report-state';
import Link from 'next/link';
import { UserRole } from '@/lib/generated-api';
import { useUserMe } from '@/lib/hooks/use-user-me';
import { mapProgress } from '@/components/reasoning-map/queries';
import { MapFailure } from '@/components/reasoning-map/map-failure';
import { MapView } from '@/components/reasoning-map/map-view';
import { mapJson } from './reasoning-map';
import { stalledAction } from './start-report';
import { Doc, ResearchProgress, Working } from './step-parts';
import type { LiveReport } from './use-live-report';

/** A step's own content: the upload box, its document, the research progress, or the outputs. */
interface StepBodyProps {
  step: Step;
  report: LiveReport;
  onStart: (file: File) => void;
  onFileLink: (link: FileLink) => void;
}

export function StepBody({ step, report, onStart, onFileLink }: StepBodyProps) {
  const { files } = report;
  const { data: user } = useUserMe();
  if (step === 'upload') {
    // A finished upload shows what was uploaded; only the current one is a drop zone.
    if (report.step !== 'upload') return <UploadedReport name={report.title} />;
    if (report.conversation.length && !report.working) {
      return (
        <Notice>
          The agent stopped before it wrote the intake. Try again on the same report, or start a new live report.
        </Notice>
      );
    }
    // A start the page didn't finish: its report is in the project, nothing was sent.
    if (report.projectId && !report.working) {
      const action = stalledAction(report.readState);
      if (action === 'wait') return <Working label="Reading the report…" />;
      if (action === 'start') {
        return <Notice>The report has been read, but the live report didn&apos;t start. Start it now.</Notice>;
      }
      return (
        <Notice>
          {report.readState === 'missing' ? 'The report never finished uploading.' : "The report couldn't be read."}{' '}
          Delete this live report, and start a new one from a PDF or DOCX that opens.
        </Notice>
      );
    }
    return <UploadBox disabled={report.working} label={report.starting} onFile={onStart} />;
  }
  if (step === 'research') {
    const items = report.research;
    const done = items.filter((item) => item.verdict).length;
    const stopped = report.step === 'research' && !report.working;
    return (
      <div className="flex flex-col gap-4">
        {stopped && !report.lastReply && (
          <Notice>
            The research stopped before it finished: {done} of {items.length} items are done. Resume it to research
            what&apos;s left (and any item you changed) and write the brief, or ask for changes to the plan.
          </Notice>
        )}
        <ResearchProgress items={items} running={report.working} />
      </div>
    );
  }
  if (step === 'outputs') {
    const addendum = fileContent(files, OUTPUT_FILES.addendum);
    const changePlan = fileContent(files, OUTPUT_FILES.changePlan);
    const { missing } = report;
    return (
      <div className="flex flex-col gap-10 [&>section+section]:border-t [&>section+section]:pt-10">
        {missing.length > 0 && (
          <Notice>
            The agent hasn&apos;t written {outputNames(missing)} from the current brief. Have it write{' '}
            {missing.length > 1 ? 'them' : 'it'} before approving.
          </Notice>
        )}
        {addendum && (
          <OutputDoc
            file={OUTPUT_FILES.addendum}
            label="For the report's readers"
            cites="addendum"
            markdown={addendum}
            onFileLink={onFileLink}
          />
        )}
        {changePlan && (
          <OutputDoc
            file={OUTPUT_FILES.changePlan}
            label="For the authors"
            markdown={changePlan}
            onFileLink={onFileLink}
          />
        )}
      </div>
    );
  }
  const content = fileContent(files, FILE_OF[step]);
  if (step === 'map') {
    const { chosen, item, detail, running } = report.map;
    if (running && item) return <Working label={mapProgress(item)} />;
    if (item?.run.status === 'failed') return <MapFailure item={item} />;
    if (!detail || !content)
      return item?.ready ? (
        <Working label="Opening map…" />
      ) : (
        <Notice>{item?.run.failure_message ?? 'Mapping stopped before all checks finished. Retry to continue.'}</Notice>
      );
    return (
      <>
        <div className="flex justify-between text-muted-foreground text-sm">
          <span>{chosen?.reused ? 'Reused a matching map' : 'Checked against the document'}</span>
          {user?.role === UserRole.Admin && chosen && (
            <Link className="underline" href={`/projects/${report.projectId}/reasoning-map?run=${chosen.run_id}`}>
              Open project map
            </Link>
          )}
        </div>
        <MapView key={chosen?.run_id} markdown={content} json={mapJson(files)} />
      </>
    );
  }
  if (!content) return <Working label="Writing…" />;
  return <Doc markdown={content} onFileLink={onFileLink} />;
}

interface OutputDocProps {
  file: string;
  label: string;
  cites?: 'brief' | 'addendum';
  markdown: string;
  onFileLink: (link: FileLink) => void;
}

function OutputDoc({ file, label, cites, markdown, onFileLink }: OutputDocProps) {
  const [copied, setCopied] = useState(false);
  return (
    <section id={fileAnchor(file)} className="flex scroll-mt-6 flex-col gap-2">
      <div className="flex items-center gap-2">
        <span className="text-muted-foreground text-xs font-semibold tracking-wide uppercase">{label}</span>
        <Button
          variant="ghost"
          size="sm"
          className="ml-auto"
          onClick={() => navigator.clipboard.writeText(markdown).then(() => setCopied(true))}
        >
          {copied ? 'Copied' : 'Copy text'}
        </Button>
      </div>
      <Doc markdown={markdown} onFileLink={onFileLink} cites={cites} />
    </section>
  );
}

function UploadedReport({ name }: { name: string | null }) {
  return (
    <div className="flex items-center gap-3 rounded-lg border px-4 py-3 text-sm">
      <FileText className="text-muted-foreground size-5 shrink-0" />
      <span className="min-w-0 flex-1 truncate">{name ?? 'The uploaded report'}</span>
    </div>
  );
}

interface UploadBoxProps {
  disabled: boolean;
  /** What a starting report is doing (uploading, being read), before the agent starts. */
  label: string | null;
  onFile: (file: File) => void;
}

function UploadBox({ disabled, label, onFile }: UploadBoxProps) {
  if (disabled) return <Working label={label ?? 'Reading the report and writing the intake…'} />;
  return (
    <label
      className="hover:bg-muted/40 flex cursor-pointer flex-col items-center gap-3 rounded-lg border border-dashed py-12 text-center"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        const file = e.dataTransfer.files[0];
        if (file) onFile(file);
      }}
    >
      <FileUp className="text-muted-foreground size-8" />
      <span className="text-sm">Drop a published report here (PDF or DOCX), or click to choose one.</span>
      <input
        type="file"
        accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        className="sr-only"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onFile(file);
        }}
      />
    </label>
  );
}

/** Why a step stopped short, and what to do about it. */
function Notice({ children }: { children: React.ReactNode }) {
  return <p className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">{children}</p>;
}

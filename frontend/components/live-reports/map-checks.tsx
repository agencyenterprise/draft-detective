'use client';

import { ChevronRight } from 'lucide-react';
import { fileAnchor, type FileLink, type RunFile } from './live-report-state';
import { MAP_DECISIONS } from './reasoning-map';
import { Doc } from './step-parts';

interface MapChecksProps {
  decisions: string | null;
  findings: RunFile[];
  onFileLink: (link: FileLink) => void;
}

/**
 * What the checks raised about the map, below it: the mapper's decision on each
 * finding, then each check's own findings, folded. The user reads them before
 * approving the map, and can contest a rejected finding.
 */
export function MapChecks({ decisions, findings, onFileLink }: MapChecksProps) {
  if (!decisions && !findings.length) return null;
  return (
    <section className="flex flex-col gap-3 border-t pt-8">
      <h3 className="text-base font-semibold">What the checks raised</h3>
      {decisions && (
        <div id={fileAnchor(MAP_DECISIONS)} className="scroll-mt-6">
          <Doc markdown={decisions} onFileLink={onFileLink} />
        </div>
      )}
      {findings.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-muted-foreground text-xs font-semibold tracking-wide uppercase">
            Each check&apos;s findings
          </p>
          {findings.map((file) => (
            <details
              key={file.name}
              id={fileAnchor(file.name)}
              className="group scroll-mt-6 rounded-md border px-3 py-2"
            >
              <summary className="flex cursor-pointer list-none items-center gap-2 text-sm">
                <ChevronRight className="text-muted-foreground size-4 transition-transform group-open:rotate-90" />
                {checkLabel(file.name)}
              </summary>
              <div className="pt-2">
                <Doc markdown={file.content} onFileLink={onFileLink} />
              </div>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

/** `map-checks/C3.md` → "C3", `map-checks/map.md` → "The map as a whole". */
function checkLabel(name: string): string {
  const id = name.replace(/^map-checks\//, '').replace(/\.md$/, '');
  return id === 'map' ? 'The map as a whole' : id;
}

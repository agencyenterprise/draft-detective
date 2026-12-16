'use client';

import { DashboardSizeBucket } from '@/lib/generated-api';
import { failureRate } from './failures-derive';
import { formatPercent } from './format';

/** Every run in the window by the size of its document, and the share that failed. */
export function SizeBreakdown({
  buckets,
  charactersPerPage,
}: {
  buckets: DashboardSizeBucket[];
  charactersPerPage: number;
}) {
  return (
    <div className="space-y-3">
      <ul className="space-y-2.5">
        {buckets.map((bucket) => {
          const rate = failureRate(bucket);
          return (
            <li key={bucket.label} className="space-y-1 text-xs">
              <div className="flex items-baseline gap-2">
                <span className="text-foreground">{bucket.label}</span>
                <span className="ml-auto tabular-nums text-muted-foreground">
                  {bucket.failed.toLocaleString('en-US')} of {bucket.runs.toLocaleString('en-US')}
                </span>
                <span className="w-10 text-right tabular-nums text-foreground">
                  {rate === null ? '—' : formatPercent(rate)}
                </span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-muted">
                <div
                  className="h-1.5 rounded-full bg-[var(--viz-critical)]"
                  // Exact ratio rather than formatPercent: "<1%" is not a CSS length.
                  style={{ width: `${(rate ?? 0) * 100}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
      <p className="text-xs text-muted-foreground">
        Pages are estimated at {charactersPerPage.toLocaleString('en-US')} characters of text a page. &quot;No document
        text&quot; means the document was never converted to text, or the run has no document.
      </p>
    </div>
  );
}

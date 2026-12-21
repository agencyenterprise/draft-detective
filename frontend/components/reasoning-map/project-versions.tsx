import { StatusIndicator } from '@/components/ui/status-indicator';
import type { MapRun } from '@/lib/generated-api';
import { RAIL_ITEM_ACTIVE, RAIL_ITEM_IDLE } from '@/lib/rail-style';
import { cn } from '@/lib/utils';
import { format } from 'date-fns';

interface VersionsProps {
  versions: MapRun[];
  failures: MapRun[];
  selectedId?: string;
  onSelect: (runId: string) => void;
}

interface RunEntryProps {
  item: MapRun;
  version?: number;
  selected: boolean;
  onSelect: (runId: string) => void;
}

function RunEntry({ item, version, selected, onSelect }: RunEntryProps) {
  const { run, checked, parent_id } = item;
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(run.id)}
        aria-current={selected ? 'page' : undefined}
        className={cn(
          'w-full cursor-pointer rounded-md px-2 py-2 text-left transition-colors',
          selected ? RAIL_ITEM_ACTIVE : RAIL_ITEM_IDLE,
        )}
      >
        {version !== undefined && (
          <span className="mb-1 flex items-center justify-between gap-2 text-[13px] leading-tight font-medium">
            <span>
              Version {version}
              {parent_id && ' · Correction'}
            </span>
            <span className="font-mono text-[11px] font-normal tabular-nums text-muted-foreground">
              {checked} {checked === 1 ? 'check' : 'checks'}
            </span>
          </span>
        )}
        <span className="flex items-center gap-2 text-[11px] text-muted-foreground">
          <StatusIndicator status={run.status} />
          {format(new Date(run.created_at), 'MMM d, h:mm a')}
        </span>
        {run.failure_message && (
          <span className="mt-1 line-clamp-2 text-xs wrap-anywhere text-muted-foreground">{run.failure_message}</span>
        )}
      </button>
    </li>
  );
}

/** Only checked maps get a version number. A stopped attempt never renumbers a map. */
export function ProjectVersions({ versions, failures, selectedId, onSelect }: VersionsProps) {
  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        <h2 className="px-2 font-mono text-[10px] tracking-wide text-muted-foreground uppercase">Map versions</h2>
        {versions.length === 0 ? (
          <p className="mt-2 px-2 text-xs text-muted-foreground">No completed versions yet.</p>
        ) : (
          <ul className="mt-2 space-y-px">
            {versions.map((item, index) => (
              <RunEntry
                key={item.run.id}
                item={item}
                version={versions.length - index}
                selected={item.run.id === selectedId}
                onSelect={onSelect}
              />
            ))}
          </ul>
        )}
        {failures.length > 0 && (
          <>
            <h2 className="mt-5 px-2 font-mono text-[10px] tracking-wide text-muted-foreground uppercase">
              Failed runs
            </h2>
            <ul className="mt-2 space-y-px">
              {failures.map((item) => (
                <RunEntry key={item.run.id} item={item} selected={item.run.id === selectedId} onSelect={onSelect} />
              ))}
            </ul>
          </>
        )}
      </div>
      <p className="shrink-0 border-t px-5 py-4 text-xs leading-relaxed text-muted-foreground">
        Each version maps the same document revision. Generating a new map keeps earlier versions available.
      </p>
    </div>
  );
}

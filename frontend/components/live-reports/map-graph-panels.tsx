'use client';

import { Input } from '@/components/ui/input';
import { Toggle } from '@/components/ui/toggle';
import { Button } from '@/components/ui/button';
import { Map as MapIcon, Maximize2, Minimize2, Search, TriangleAlert } from 'lucide-react';
import type { LinkKind } from './map-graph';

/** How each kind of link is drawn: the reason's basis, and a fact derived from data. */
export const LINK_STYLES: Record<LinkKind, { stroke: string; dash?: string; label: string }> = {
  stated: { stroke: 'var(--muted-foreground)', label: 'Reason stated' },
  inferred: { stroke: 'var(--muted-foreground)', dash: '6 4', label: 'Reason inferred' },
  'not explicit': { stroke: 'var(--destructive)', label: 'Reason not explicit' },
  derived: { stroke: 'var(--muted-foreground)', dash: '2 3', label: 'Derived from data' },
};

interface ToolbarProps {
  query: string;
  onQuery: (query: string) => void;
  /** Moves to the next item the query finds. */
  onNext: () => void;
  found: number;
  at: number;
  weakCount: number;
  weakOnly: boolean;
  onWeakOnly: (on: boolean) => void;
  /** The item whose chain is shown alone, if any. */
  isolated: string | null;
  onWhole: () => void;
  /** Whether the graph fills the window. */
  expanded: boolean;
  onExpand: (expanded: boolean) => void;
}

/** Search for an item, light the map's weak spots, go back to the whole map from one chain, and fill the window. */
export function GraphToolbar(props: ToolbarProps) {
  const { query, onQuery, onNext, found, at, weakCount, weakOnly, onWeakOnly, isolated, onWhole, expanded, onExpand } =
    props;
  return (
    <div className="bg-card/95 flex max-w-[calc(100cqw-1.5rem)] flex-wrap items-center gap-2 rounded-md border p-1.5 shadow-sm">
      <div className="relative">
        <Search className="text-muted-foreground absolute top-1/2 left-2 size-3.5 -translate-y-1/2" />
        <Input
          value={query}
          onChange={(e) => onQuery(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && onNext()}
          placeholder="Find an id or words"
          aria-label="Find an item"
          className="h-8 w-44 pl-7 text-xs"
        />
      </div>
      {query.trim() && (
        <span className="text-muted-foreground text-xs tabular-nums">
          {!found ? 'None found' : at ? `${at} of ${found}` : `${found} found`}
        </span>
      )}
      <Toggle
        size="sm"
        variant="outline"
        pressed={weakOnly}
        onPressedChange={onWeakOnly}
        disabled={!weakCount}
        className="h-8 text-xs"
      >
        <TriangleAlert className="text-rose-500" />
        Weak spots ({weakCount})
      </Toggle>
      {isolated && (
        <Button
          variant="outline"
          size="sm"
          className="h-8 text-xs"
          onClick={onWhole}
          title={`Showing only ${isolated}'s chain`}
        >
          <MapIcon />
          Whole map
        </Button>
      )}
      <Button
        variant="outline"
        size="icon"
        className="size-8"
        onClick={() => onExpand(!expanded)}
        aria-label={expanded ? 'Back to the page' : 'Fill the window'}
        title={expanded ? 'Back to the page (Esc)' : 'Fill the window'}
      >
        {expanded ? <Minimize2 /> : <Maximize2 />}
      </Button>
    </div>
  );
}

/** What the link styles mean. */
export function GraphLegend() {
  return (
    <div className="bg-card/95 text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border px-2.5 py-1.5 text-[11px] shadow-sm">
      {Object.entries(LINK_STYLES).map(([kind, style]) => (
        <span key={kind} className="flex items-center gap-1.5">
          <svg width="28" height="6" aria-hidden>
            <line x1="0" y1="3" x2="28" y2="3" stroke={style.stroke} strokeWidth="2" strokeDasharray={style.dash} />
          </svg>
          {style.label}
        </span>
      ))}
      <span>Click an item to trace what it rests on and what rests on it.</span>
    </div>
  );
}

'use client';

import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Focus, X } from 'lucide-react';
import type { GraphNode } from './map-graph';
import { ItemCard, useDocumentReferences } from './reference-pill';

interface GraphCardProps {
  node: GraphNode;
  weak?: string[];
  restsOn: string[];
  supports: string[];
  onGo: (id: string) => void;
  onClose: () => void;
  /** Shows the item's chain alone; absent when it already is. */
  onIsolate?: () => void;
  className?: string;
}

/**
 * The item in focus: the same card the Map tab opens, what's thin about it, and
 * the items one step either way, which walk the graph when clicked.
 */
export function GraphCard({ node, weak, restsOn, supports, onGo, onClose, onIsolate, className }: GraphCardProps) {
  // The Map tab's card reads the rendered map, which also names a table's summary: prefer it.
  const item = useDocumentReferences('brief')?.items[node.id] ?? node.item;
  return (
    <div
      className={cn(
        'bg-popover text-popover-foreground relative flex w-80 max-w-full flex-col gap-1.5 rounded-md border p-3 text-sm shadow-md',
        className,
      )}
    >
      <Button
        variant="ghost"
        size="icon"
        className="absolute top-1 right-1 size-6"
        onClick={onClose}
        aria-label="Close"
      >
        <X className="size-3.5" />
      </Button>
      <ItemCard item={item} />
      {weak?.map((why) => (
        <p key={why} className="text-xs text-rose-600 dark:text-rose-400">
          {why}
        </p>
      ))}
      <Steps label="Rests on" ids={restsOn} onGo={onGo} />
      <Steps label="Supports" ids={supports} onGo={onGo} />
      {onIsolate && (
        <Button variant="outline" size="sm" className="mt-1 h-7 self-start text-xs" onClick={onIsolate}>
          <Focus className="size-3.5" />
          Only this chain
        </Button>
      )}
    </div>
  );
}

function Steps({ label, ids, onGo }: { label: string; ids: string[]; onGo: (id: string) => void }) {
  if (!ids.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1 text-xs">
      <span className="text-muted-foreground mr-0.5">{label}</span>
      {ids.map((id) => (
        <button
          key={id}
          type="button"
          onClick={() => onGo(id)}
          className="bg-primary/10 text-primary hover:bg-primary/20 focus-visible:ring-ring rounded px-1 font-mono font-medium focus-visible:ring-2 focus-visible:outline-none"
        >
          {id}
        </button>
      ))}
    </div>
  );
}

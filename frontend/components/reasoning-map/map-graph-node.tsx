'use client';

import { cn } from '@/lib/utils';
import { Handle, Position, useViewportStore, type Node, type NodeProps } from '@xyflow/react';
import { TriangleAlert } from 'lucide-react';
import type { GraphNode, Layer } from './map-graph';
import { NODE_HEIGHT, NODE_WIDTH, READABLE_ZOOM } from './map-graph-layout';

/** How an item stands in the current view: the one in focus, part of its chain, faded out, or plain. */
export type Emphasis = 'focus' | 'lit' | 'dim' | 'plain';

export type ItemNode = Node<{ node: GraphNode; weak?: string[]; emphasis: Emphasis }, 'item'>;
export type HeaderNode = Node<{ title: string; count: number }, 'header'>;

export const LAYER_TITLES: Record<Layer, string> = {
  R: 'Recommendations',
  C: 'Claims',
  F: 'Facts',
  D: 'Data',
};

const ACCENTS: Record<Layer, string> = {
  R: 'border-l-violet-500',
  C: 'border-l-sky-500',
  F: 'border-l-emerald-500',
  D: 'border-l-amber-500',
};

const EMPHASIS: Record<Emphasis, string> = {
  focus: 'ring-primary shadow-lg ring-2',
  lit: 'ring-primary/40 shadow-md ring-1',
  dim: 'opacity-25',
  plain: '',
};

/** One item of the map: its id, its tag, and the start of its text, or just its id when zoomed out. */
export function ItemNodeView({ data }: NodeProps<ItemNode>) {
  const { node, weak, emphasis } = data;
  const far = useViewportStore((s) => s.transform[2] < READABLE_ZOOM);
  return (
    <div
      style={{ width: NODE_WIDTH, height: NODE_HEIGHT }}
      className={cn(
        'bg-card text-card-foreground flex cursor-pointer flex-col gap-0.5 rounded-md border border-l-4 px-2.5 py-1.5 text-xs transition-opacity',
        ACCENTS[node.layer],
        EMPHASIS[emphasis],
        weak && 'border-rose-300 dark:border-rose-800',
      )}
      title={weak?.join('\n')}
    >
      <Handle type="target" position={Position.Left} isConnectable={false} className="!opacity-0" />
      <div className={cn('flex items-center gap-1.5', far && 'h-full')}>
        <span className={cn('font-mono font-semibold', far && 'text-3xl')}>{node.id}</span>
        {node.tag && (
          <span className={cn('bg-muted text-muted-foreground rounded px-1', far ? 'text-lg' : 'text-[10px]')}>
            {node.tag}
          </span>
        )}
        {weak && (
          <TriangleAlert
            className={cn('ml-auto shrink-0 text-rose-500', far ? 'size-8' : 'size-3.5')}
            aria-label={weak.join(' ')}
          />
        )}
      </div>
      {!far && <p className="text-muted-foreground line-clamp-2 leading-snug">{node.item.text}</p>}
      <Handle type="source" position={Position.Right} isConnectable={false} className="!opacity-0" />
    </div>
  );
}

/** A column's title, above its first item. */
export function HeaderNodeView({ data }: NodeProps<HeaderNode>) {
  const far = useViewportStore((s) => s.transform[2] < READABLE_ZOOM);
  return (
    <div
      style={{ width: NODE_WIDTH }}
      className={cn(
        'text-muted-foreground font-semibold tracking-wide whitespace-nowrap uppercase',
        far ? 'text-2xl' : 'text-xs',
      )}
    >
      {data.title} <span className="font-normal">({data.count})</span>
    </div>
  );
}

export const NODE_TYPES = { item: ItemNodeView, header: HeaderNodeView };

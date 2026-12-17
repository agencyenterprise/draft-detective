'use client';

import '@xyflow/react/dist/style.css';
import {
  Background,
  Controls,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useViewportStore,
} from '@xyflow/react';
import { useTheme } from 'next-themes';
import { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { scrollToGraph, useGraphLink, type GraphFocus } from './graph-link';
import { GraphCard } from './map-graph-card';
import {
  chainLinks,
  chainOf,
  findItems,
  mapGraph,
  neighboursOf,
  subgraph,
  weakSpots,
  type Layer,
  type MapGraph,
} from './map-graph';
import { flowEdges, flowNodes, type Lit } from './map-graph-elements';
import { frameFor, layoutGraph, NODE_HEIGHT, NODE_WIDTH } from './map-graph-layout';
import { NODE_TYPES, type ItemNode } from './map-graph-node';
import { GraphLegend, GraphToolbar } from './map-graph-panels';

// Room for the toolbar above and the legend below, and for the card on the right when an item is open.
const MAP_PADDING = { top: '72px', bottom: '100px', x: '24px' } as const;
const CHAIN_PADDING = { top: '72px', bottom: '100px', left: '24px', right: '360px' } as const;
const CHAIN_MARGINS = { top: 72, right: 360, bottom: 100, left: 24 };
const MINIMAP_COLORS: Record<Layer, string> = { R: '#8b5cf6', C: '#0ea5e9', F: '#10b981', D: '#f59e0b' };

/** Which chain the graph shows alone, if any, and the item to open first. */
interface View {
  isolated: string | null;
  selected: string | null;
  /** The pill request it opened on, so asking again for the same item opens it afresh. */
  seq?: number;
}

/** The view a pill's request opens: the item's chain alone, its card open. */
function viewFor(graph: MapGraph | null, focus: GraphFocus | null): View {
  if (!focus || !graph?.nodes.some((n) => n.id === focus.id)) return { isolated: null, selected: null };
  return { isolated: focus.id, selected: focus.id, seq: focus.seq };
}

/** The reasoning map as a graph: recommendations on the left, down to the data on the right. */
export function MapGraphView({ json }: { json: string }) {
  const graph = useMemo(() => mapGraph(json), [json]);
  const { focus } = useGraphLink();
  const [view, setView] = useState<View>(() => viewFor(graph, focus));
  const [shownFocus, setShownFocus] = useState(focus?.seq);
  if (focus && focus.seq !== shownFocus) {
    setShownFocus(focus.seq);
    setView(viewFor(graph, focus));
  }
  // Full window: the graph moves to the top of the page, above everything, until Escape.
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      setExpanded(false);
      scrollToGraph();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [expanded]);
  if (!graph) {
    return <p className="text-muted-foreground text-sm">The map&apos;s JSON has no items to draw yet.</p>;
  }
  const box = (
    <div
      className={
        expanded
          ? 'bg-background fixed inset-0 z-50'
          : // As wide as the reading area, past the column's margins, and as tall as the screen leaves.
            'ml-[calc(50%-50cqw+1.5rem)] h-[calc(100dvh-14rem)] min-h-[480px] w-[calc(100cqw-3rem)] overflow-hidden rounded-md border'
      }
    >
      {/* A new view of the graph, or a new size, lays it out afresh and fits it. */}
      <ReactFlowProvider key={`${view.isolated ?? ''}:${view.seq ?? ''}:${expanded}`}>
        <Canvas
          graph={graph}
          view={view}
          onView={setView}
          expanded={expanded}
          onExpand={(on, selected) => {
            setView({ ...view, selected });
            setExpanded(on);
            // Back on the page, where the graph was.
            if (!on) scrollToGraph();
          }}
        />
      </ReactFlowProvider>
    </div>
  );
  // The reading column is a size container, which would hold a fixed box inside it: lift it out.
  return expanded ? createPortal(box, document.body) : box;
}

interface CanvasProps {
  graph: MapGraph;
  view: View;
  onView: (view: View) => void;
  expanded: boolean;
  /** Fills the window, or goes back to the page, keeping the item open. */
  onExpand: (expanded: boolean, selected: string | null) => void;
}

function Canvas({ graph, view, onView, expanded, onExpand }: CanvasProps) {
  const flow = useReactFlow();
  const { resolvedTheme } = useTheme();
  const width = useViewportStore((s) => s.width);
  const height = useViewportStore((s) => s.height);
  const shown = useMemo(
    () => (view.isolated ? subgraph(graph, chainOf(graph, view.isolated)) : graph),
    [graph, view.isolated],
  );
  const points = useMemo(() => layoutGraph(shown), [shown]);
  const spots = useMemo(() => weakSpots(graph), [graph]);
  const [selected, setSelected] = useState(view.selected);
  const [hovered, setHovered] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [found, setFound] = useState(0);
  const [weakOnly, setWeakOnly] = useState(false);
  const matches = useMemo(() => findItems(shown, query), [shown, query]);

  // What's lit: the chain of the item in focus, else what the search finds, else the weak spots.
  const focus = selected ?? hovered;
  const lit = useMemo((): Lit | null => {
    if (focus) return { items: chainOf(shown, focus), links: chainLinks(shown, focus), focus };
    if (query.trim()) return { items: new Set(matches), links: new Set(), focus: null };
    if (weakOnly) return { items: new Set(spots.keys()), links: new Set(), focus: null };
    return null;
  }, [shown, focus, query, matches, weakOnly, spots]);
  const nodes = useMemo(() => flowNodes(shown, points, spots, lit), [shown, points, spots, lit]);
  const edges = useMemo(() => flowEdges(shown, lit), [shown, lit]);

  // Opening an item frames its chain when it can be read whole, else the item itself.
  const go = (id: string) => {
    setSelected(id);
    const chain = [...chainOf(shown, id)].map((n) => points.get(n)!);
    const frame = frameFor(chain, { width, height }, CHAIN_MARGINS);
    if (frame) {
      void flow.setCenter(frame.x, frame.y, { zoom: frame.zoom, duration: 400 });
      return;
    }
    const zoom = Math.max(flow.getZoom(), 0.8);
    const at = points.get(id)!;
    const x = at.x + NODE_WIDTH / 2 + (CHAIN_MARGINS.right - CHAIN_MARGINS.left) / 2 / zoom;
    void flow.setCenter(x, at.y + NODE_HEIGHT / 2, { zoom, duration: 400 });
  };
  const next = () => {
    if (!matches.length) return;
    const at = found % matches.length;
    setFound(at + 1);
    go(matches[at]);
  };
  const node = selected ? shown.nodes.find((n) => n.id === selected) : undefined;
  const padding = selected ? CHAIN_PADDING : MAP_PADDING;

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={NODE_TYPES}
      forceColorMode={resolvedTheme === 'dark' ? 'dark' : 'light'}
      fitView
      fitViewOptions={{ padding }}
      minZoom={0.05}
      maxZoom={2}
      nodesDraggable={false}
      nodesConnectable={false}
      elementsSelectable={false}
      // Scrolling moves along the columns, as on a page; pinching (or ctrl and scroll) zooms.
      panOnScroll
      zoomOnScroll={false}
      onNodeClick={(_, n) => n.type === 'item' && go(n.id)}
      onNodeMouseEnter={(_, n) => n.type === 'item' && setHovered(n.id)}
      onNodeMouseLeave={() => setHovered(null)}
      onMouseLeave={() => setHovered(null)}
      onPaneClick={() => setSelected(null)}
    >
      <Background gap={24} size={1} />
      <Panel position="top-left">
        <GraphToolbar
          query={query}
          onQuery={(q) => {
            setQuery(q);
            setFound(0);
            setSelected(null);
          }}
          onNext={next}
          found={matches.length}
          at={found}
          weakCount={spots.size}
          weakOnly={weakOnly}
          onWeakOnly={(on) => {
            setWeakOnly(on);
            setSelected(null);
          }}
          isolated={view.isolated}
          onWhole={() => onView({ isolated: null, selected })}
          expanded={expanded}
          onExpand={(on) => onExpand(on, selected)}
        />
      </Panel>
      {node && (
        <Panel position="top-right" className="max-h-[calc(100%-2rem)] overflow-y-auto">
          <GraphCard
            node={node}
            weak={spots.get(node.id)}
            {...neighboursOf(shown, node.id)}
            onGo={go}
            onClose={() => setSelected(null)}
            onIsolate={view.isolated === node.id ? undefined : () => onView({ isolated: node.id, selected: node.id })}
          />
        </Panel>
      )}
      <Panel position="bottom-center">
        <GraphLegend />
      </Panel>
      <Controls showInteractive={false} fitViewOptions={{ padding: MAP_PADDING }} />
      {!node && (
        <MiniMap
          pannable
          zoomable
          nodeColor={(n) => (n.type === 'item' ? MINIMAP_COLORS[(n as ItemNode).data.node.layer] : 'transparent')}
        />
      )}
    </ReactFlow>
  );
}

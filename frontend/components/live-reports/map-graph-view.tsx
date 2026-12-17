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
import { useMemo, useState } from 'react';
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog';
import { MAP_GRAPH_ID, scrollToGraph, WHOLE_MAP, type GraphView } from './graph-link';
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
import {
  frameFor,
  layoutGraph,
  marginsFor,
  NODE_HEIGHT,
  NODE_WIDTH,
  WIDE_CANVAS,
  type Margins,
} from './map-graph-layout';
import { NODE_TYPES, type ItemNode } from './map-graph-node';
import { GraphLegend, GraphToolbar } from './map-graph-panels';

// Room for the toolbar above and the legend below, and for the card on the right when an item is open.
/** Margins as React Flow takes padding. */
const asPadding = (m: Margins) =>
  ({
    top: `${m.top}px`,
    right: `${m.right}px`,
    bottom: `${m.bottom}px`,
    left: `${m.left}px`,
  }) as const;
const MINIMAP_COLORS: Record<Layer, string> = { R: '#8b5cf6', C: '#0ea5e9', F: '#10b981', D: '#f59e0b' };

interface MapGraphViewProps {
  json: string;
  view: GraphView;
  onView: (view: GraphView) => void;
}

/** The reasoning map as a graph: recommendations on the left, down to the data on the right. */
export function MapGraphView({ json, view: asked, onView }: MapGraphViewProps) {
  const graph = useMemo(() => mapGraph(json), [json]);
  // A request for an item the map doesn't hold shows the whole map.
  const view = asked.isolated && !graph?.nodes.some((n) => n.id === asked.isolated) ? WHOLE_MAP : asked;
  // Full window: a dialog the size of the window, so focus stays in the graph and
  // the page behind is out of reach until Escape or the button closes it.
  const [expanded, setExpanded] = useState(false);
  const expand = (on: boolean) => {
    setExpanded(on);
    // Back on the page: where the graph was, with focus on the button that left it.
    if (!on) {
      scrollToGraph();
      requestAnimationFrame(() => requestAnimationFrame(() => fillButton()?.focus()));
    }
  };
  if (!graph) {
    return <p className="text-muted-foreground text-sm">The map&apos;s JSON has no items to draw yet.</p>;
  }
  // A new view of the graph, or a new size, lays it out afresh and fits it.
  const canvas = (
    <ReactFlowProvider key={`${view.isolated ?? ''}:${view.seq ?? ''}:${expanded}`}>
      <Canvas graph={graph} view={view} onView={onView} expanded={expanded} onExpand={expand} />
    </ReactFlowProvider>
  );
  if (expanded) {
    return (
      <Dialog open onOpenChange={(open) => !open && expand(false)}>
        <DialogContent
          showCloseButton={false}
          aria-describedby={undefined}
          className="@container/graph top-0 left-0 block h-dvh w-screen max-w-none translate-x-0 translate-y-0 rounded-none border-0 p-0 sm:max-w-none"
        >
          <DialogTitle className="sr-only">Reasoning map graph</DialogTitle>
          {canvas}
        </DialogContent>
      </Dialog>
    );
  }
  return (
    // As wide as the reading area, past the column's margins, and as tall as the screen leaves.
    <div className="@container/graph ml-[calc(50%-50cqw+1.5rem)] h-[calc(100dvh-14rem)] min-h-[480px] w-[calc(100cqw-3rem)] overflow-hidden rounded-md border">
      {canvas}
    </div>
  );
}

/** The graph's own Fill the window button, on the page. */
function fillButton(): HTMLButtonElement | null {
  return document.querySelector(`#${MAP_GRAPH_ID} button[aria-label="Fill the window"]`);
}

interface CanvasProps {
  graph: MapGraph;
  view: GraphView;
  onView: (view: GraphView) => void;
  expanded: boolean;
  /** Fills the window, or goes back to the page. */
  onExpand: (expanded: boolean) => void;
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
  // The open item is part of the view, so it stays open across a new size or a return to the tab.
  const selected = view.selected;
  const setSelected = (id: string | null) => onView({ ...view, selected: id });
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
    const margins = marginsFor({ width, height }, true);
    const frame = frameFor(chain, { width, height }, margins);
    if (frame) {
      void flow.setCenter(frame.x, frame.y, { zoom: frame.zoom, duration: 400 });
      return;
    }
    const zoom = Math.max(flow.getZoom(), 0.8);
    const at = points.get(id)!;
    const x = at.x + NODE_WIDTH / 2 + (margins.right - margins.left) / 2 / zoom;
    const y = at.y + NODE_HEIGHT / 2 + (margins.bottom - margins.top) / 2 / zoom;
    void flow.setCenter(x, y, { zoom, duration: 400 });
  };
  const next = () => {
    if (!matches.length) return;
    const at = found % matches.length;
    setFound(at + 1);
    go(matches[at]);
  };
  const node = selected ? shown.nodes.find((n) => n.id === selected) : undefined;
  const narrow = width > 0 && width < WIDE_CANVAS;
  const padding = asPadding(marginsFor({ width, height }, selected !== null));
  const mapPadding = asPadding(marginsFor({ width, height }, false));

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
          onExpand={onExpand}
        />
      </Panel>
      {node && (
        <Panel
          position={narrow ? 'bottom-center' : 'top-right'}
          className={
            narrow ? 'max-h-[45%] w-[calc(100%-2rem)] overflow-y-auto' : 'max-h-[calc(100%-2rem)] overflow-y-auto'
          }
        >
          <GraphCard
            node={node}
            weak={spots.get(node.id)}
            {...neighboursOf(shown, node.id)}
            onGo={go}
            onClose={() => setSelected(null)}
            className={narrow ? 'w-full' : undefined}
            onIsolate={view.isolated === node.id ? undefined : () => onView({ isolated: node.id, selected: node.id })}
          />
        </Panel>
      )}
      {!(narrow && node) && (
        <Panel position="bottom-center">
          <GraphLegend />
        </Panel>
      )}
      {/* A narrow canvas has no room for the zoom buttons beside an open card, nor for the minimap. */}
      {!(narrow && node) && <Controls showInteractive={false} fitViewOptions={{ padding: mapPadding }} />}
      {!node && !narrow && (
        <MiniMap
          pannable
          zoomable
          nodeColor={(n) => (n.type === 'item' ? MINIMAP_COLORS[(n as ItemNode).data.node.layer] : 'transparent')}
        />
      )}
    </ReactFlow>
  );
}

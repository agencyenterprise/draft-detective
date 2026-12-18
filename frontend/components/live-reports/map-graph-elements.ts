/**
 * The graph as React Flow draws it: an item node per map item, a title over each
 * layer's first column, and a link per "rests on", styled by its basis and
 * faded or lit by what the view is showing.
 */

import type { Edge } from '@xyflow/react';
import type { Layer, MapGraph } from './map-graph';
import { NODE_HEIGHT, NODE_WIDTH, type Point } from './map-graph-layout';
import { LAYER_TITLES, type Emphasis, type HeaderNode, type ItemNode } from './map-graph-node';
import { LINK_STYLES } from './map-graph-panels';

/** What the view lights, and the item in focus; null lights everything. */
export interface Lit {
  items: Set<string>;
  links: Set<string>;
  focus: string | null;
}

export function flowNodes(
  graph: MapGraph,
  points: Map<string, Point>,
  spots: Map<string, string[]>,
  lit: Lit | null,
): (ItemNode | HeaderNode)[] {
  const emphasis = (id: string): Emphasis =>
    !lit ? 'plain' : id === lit.focus ? 'focus' : lit.items.has(id) ? 'lit' : 'dim';
  const items = graph.nodes.map((node): ItemNode => ({
    id: node.id,
    type: 'item',
    position: points.get(node.id)!,
    width: NODE_WIDTH,
    height: NODE_HEIGHT,
    data: { node, weak: spots.get(node.id), emphasis: emphasis(node.id) },
  }));
  return [...headers(graph, points), ...items];
}

export function flowEdges(graph: MapGraph, lit: Lit | null): Edge[] {
  return graph.links.map((link): Edge => {
    const style = LINK_STYLES[link.kind];
    const on = lit?.links.has(link.id);
    return {
      id: link.id,
      source: link.source,
      target: link.target,
      focusable: false,
      zIndex: on ? 1 : 0,
      style: {
        stroke: style.stroke,
        strokeDasharray: style.dash,
        strokeWidth: on ? 2.5 : 1.25,
        opacity: on ? 1 : lit ? 0.06 : 0.45,
      },
    };
  });
}

/** Each layer's title, above the first column it's drawn in. */
function headers(graph: MapGraph, points: Map<string, Point>): HeaderNode[] {
  const out: HeaderNode[] = [];
  for (const layer of ['R', 'C', 'F', 'D'] as Layer[]) {
    const nodes = graph.nodes.filter((n) => n.layer === layer);
    if (!nodes.length) continue;
    const first = Math.min(...nodes.map((n) => n.column));
    const tops = nodes.filter((n) => n.column === first).map((n) => points.get(n.id)!);
    out.push({
      id: `header-${layer}`,
      type: 'header',
      position: { x: tops[0].x, y: Math.min(...tops.map((p) => p.y)) - 44 },
      data: { title: LAYER_TITLES[layer], count: nodes.length },
      selectable: false,
    });
  }
  return out;
}

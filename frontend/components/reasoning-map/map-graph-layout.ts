/**
 * Where each item of the map's graph is drawn. The columns are the map's layers,
 * so only two things are left to choose: the order down each column, which
 * barycenter sweeps pick to keep links from crossing, and each item's height,
 * which puts it level with what it links to without overlapping its neighbours.
 */

import type { MapGraph } from './map-graph';

export const NODE_WIDTH = 248;
export const NODE_HEIGHT = 68;
const COLUMN_GAP = 150;
const ROW_GAP = 14;
const STEP = NODE_HEIGHT + ROW_GAP;
const SWEEPS = 6;

/** Below this zoom an item's text is too small to read. */
export const READABLE_ZOOM = 0.6;

export interface Point {
  x: number;
  y: number;
}

/** The top-left corner of each item, by id. */
export function layoutGraph(graph: MapGraph): Map<string, Point> {
  const columns = orderColumns(graph);
  const neighbours = neighbourMap(graph);
  const tallest = columns.reduce((a, b) => (b.length > a.length ? b : a), []);
  const y = new Map<string, number>();
  for (const column of columns) {
    const top = ((tallest.length - column.length) * STEP) / 2;
    column.forEach((id, i) => y.set(id, top + i * STEP));
  }
  for (let pass = 0; pass < SWEEPS; pass++) {
    for (const column of columns) {
      if (column === tallest) continue;
      const wanted = column.map((id) => mean(neighbours.get(id)!.map((n) => y.get(n)!)) ?? y.get(id)!);
      spread(wanted).forEach((top, i) => y.set(column[i], top));
    }
  }
  const points = new Map<string, Point>();
  columns.forEach((column, c) =>
    column.forEach((id) => points.set(id, { x: c * (NODE_WIDTH + COLUMN_GAP), y: y.get(id)! })),
  );
  return points;
}

/** Room kept free around what's framed, in screen pixels: for the toolbar, the legend and the card. */
export interface Margins {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

/** Below this width the card sits at the bottom, under the graph, not beside it. */
export const WIDE_CANVAS = 760;

/**
 * The room the toolbar, the legend and the card take, for a canvas of this size:
 * the card on the right of a wide canvas, across the bottom half of a narrow one,
 * where the toolbar may also wrap onto more rows.
 */
export function marginsFor(view: { width: number; height: number }, card: boolean): Margins {
  const narrow = view.width < WIDE_CANVAS;
  const top = narrow ? 120 : 72;
  if (!card) return { top, right: 24, bottom: 100, left: 24 };
  return narrow
    ? { top, right: 24, bottom: Math.round(view.height / 2), left: 24 }
    : { top, right: 360, bottom: 100, left: 24 };
}

/**
 * Where to centre the view, and at what zoom, so these items fill what the
 * margins leave free, at most at 1.1; null when they'd be too small to read.
 */
export function frameFor(
  points: Point[],
  view: { width: number; height: number },
  margins: Margins,
): { x: number; y: number; zoom: number } | null {
  if (!points.length) return null;
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const left = Math.min(...xs);
  const top = Math.min(...ys);
  const width = Math.max(...xs) - left + NODE_WIDTH;
  const height = Math.max(...ys) - top + NODE_HEIGHT;
  const zoom = Math.min(
    (view.width - margins.left - margins.right) / width,
    (view.height - margins.top - margins.bottom) / height,
    1.1,
  );
  if (zoom < READABLE_ZOOM) return null;
  // The view's centre sits between the margins, so shift by half their difference.
  return {
    x: left + width / 2 + (margins.right - margins.left) / 2 / zoom,
    y: top + height / 2 + (margins.bottom - margins.top) / 2 / zoom,
    zoom,
  };
}

/** Each column's ids, top to bottom: report order first, then sweeps toward each item's neighbours. */
export function orderColumns(graph: MapGraph): string[][] {
  const count = Math.max(0, ...graph.nodes.map((n) => n.column)) + 1;
  const columns: string[][] = Array.from({ length: count }, () => []);
  for (const n of [...graph.nodes].sort((a, b) => idOrder(a.id, b.id))) columns[n.column].push(n.id);
  const neighbours = neighbourMap(graph);
  const columnOf = new Map(graph.nodes.map((n) => [n.id, n.column]));
  const rank = new Map<string, number>();
  const rerank = (column: string[]) => column.forEach((id, i) => rank.set(id, (i + 0.5) / column.length));
  columns.forEach(rerank);
  for (let pass = 0; pass < SWEEPS; pass++) {
    const rightward = pass % 2 === 0;
    const order = rightward ? columns.map((_, i) => i) : columns.map((_, i) => count - 1 - i);
    for (const c of order) {
      const side = (n: string) => (rightward ? columnOf.get(n)! < c : columnOf.get(n)! > c);
      const key = new Map(
        columns[c].map((id) => [
          id,
          mean(
            neighbours
              .get(id)!
              .filter(side)
              .map((n) => rank.get(n)!),
          ) ?? rank.get(id)!,
        ]),
      );
      columns[c].sort((a, b) => key.get(a)! - key.get(b)!);
      rerank(columns[c]);
    }
  }
  return columns;
}

/**
 * Tops as close to the wanted ones as they can be while keeping their order and a
 * row apart: least squares under order constraints, solved by pooling adjacent
 * violators once each top is shifted by its place in the column.
 */
export function spread(wanted: number[]): number[] {
  const blocks: { sum: number; size: number }[] = [];
  wanted.forEach((w, i) => {
    blocks.push({ sum: w - i * STEP, size: 1 });
    while (blocks.length > 1) {
      const [a, b] = blocks.slice(-2);
      if (a.sum / a.size <= b.sum / b.size) break;
      blocks.splice(-2, 2, { sum: a.sum + b.sum, size: a.size + b.size });
    }
  });
  const tops: number[] = [];
  for (const b of blocks) for (let k = 0; k < b.size; k++) tops.push(b.sum / b.size + tops.length * STEP);
  return tops;
}

function neighbourMap(graph: MapGraph): Map<string, string[]> {
  const map = new Map(graph.nodes.map((n) => [n.id, [] as string[]]));
  for (const l of graph.links) {
    map.get(l.source)?.push(l.target);
    map.get(l.target)?.push(l.source);
  }
  return map;
}

function mean(values: number[]): number | undefined {
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : undefined;
}

/** F2 before F10. */
function idOrder(a: string, b: string): number {
  return a.localeCompare(b, undefined, { numeric: true });
}

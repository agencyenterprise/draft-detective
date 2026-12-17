/**
 * The reasoning map as a graph: its items as nodes and what each rests on as
 * links, read from `reasoning-map.json`. Recommendations come first and the data
 * last, so a link points from a conclusion to its evidence. Also the questions
 * the graph view asks of it: an item's chain, the map's weak spots, and search.
 */

import type { PlanItem } from './references';

export type Layer = 'R' | 'C' | 'F' | 'D';

/** How a link follows: a claim's or recommendation's basis, or a fact derived from data. */
export type LinkKind = 'stated' | 'inferred' | 'not explicit' | 'derived';

export interface GraphNode {
  id: string;
  layer: Layer;
  /** The column it's drawn in: a claim that another claim rests on sits to the right of it, nearer the evidence. */
  column: number;
  /** "Table 2" for a fact summarising a numbered table or figure, "Table" for one without a number. */
  tag?: string;
  item: PlanItem;
}

export interface GraphLink {
  id: string;
  /** The item that rests on `target`. */
  source: string;
  target: string;
  kind: LinkKind;
}

export interface MapGraph {
  nodes: GraphNode[];
  links: GraphLink[];
}

const KINDS: Record<Layer, string> = { R: 'Recommendation', C: 'Claim', F: 'Fact', D: 'Data' };
const LISTS: [string, Layer][] = [
  ['recommendations', 'R'],
  ['claims', 'C'],
  ['facts', 'F'],
  ['data', 'D'],
];

type Raw = Record<string, unknown>;
const text = (value: unknown): string | undefined => (typeof value === 'string' && value.trim() ? value : undefined);
const ids = (value: unknown): string[] => (Array.isArray(value) ? value.filter((v) => typeof v === 'string') : []);

/** The map's graph, or null when the JSON is missing, doesn't parse or holds no items. */
export function mapGraph(json: string | null): MapGraph | null {
  let map: Raw;
  try {
    map = JSON.parse(json ?? '') as Raw;
  } catch {
    return null;
  }
  if (!map || typeof map !== 'object') return null;
  const raws: [Raw, Layer][] = LISTS.flatMap(([key, layer]) =>
    (Array.isArray(map[key]) ? (map[key] as Raw[]) : [])
      .filter((r) => r && typeof r === 'object' && text(r.id))
      .map((r): [Raw, Layer] => [r, layer]),
  );
  if (!raws.length) return null;
  const known = new Set(raws.map(([r]) => r.id as string));
  const links = new Map<string, GraphLink>();
  for (const [raw, layer] of raws) {
    const source = raw.id as string;
    const derived = layer === 'F' ? ((raw.derived ?? {}) as Raw) : {};
    const targets = layer === 'F' ? ids(derived.data) : ids(raw.rests_on);
    const kind = layer === 'F' ? 'derived' : basisOf(raw);
    for (const target of targets) {
      if (target !== source && known.has(target))
        links.set(`${source}->${target}`, { id: `${source}->${target}`, source, target, kind });
    }
  }
  const depth = claimDepths(raws, [...links.values()]);
  const deepest = Math.max(0, ...depth.values());
  const columnOf = (id: string, layer: Layer) =>
    layer === 'R' ? 0 : layer === 'C' ? 1 + deepest - (depth.get(id) ?? 0) : layer === 'F' ? 2 + deepest : 3 + deepest;
  const nodes = raws.map(([raw, layer]): GraphNode => {
    const id = raw.id as string;
    return { id, layer, column: columnOf(id, layer), tag: tagOf(raw, layer), item: itemOf(raw, layer) };
  });
  return { nodes, links: [...links.values()] };
}

function basisOf(raw: Raw): LinkKind {
  const basis = text(((raw.because ?? {}) as Raw).basis) ?? 'stated';
  return basis === 'inferred' || basis === 'not explicit' ? basis : 'stated';
}

function tagOf(raw: Raw, layer: Layer): string | undefined {
  if (layer !== 'F') return undefined;
  const kind = raw.kind ?? legacyKind(raw);
  if (kind !== 'table' && kind !== 'figure') return undefined;
  return text(raw.label) ?? titleLabel(text(raw.anchor) ?? '') ?? (kind === 'table' ? 'Table' : 'Figure');
}

/**
 * Maps written before `kind` marked a table's or figure's fact with `from_table`:
 * a figure when its title opens with "Figure", else a table, as the backend reads them.
 */
function legacyKind(raw: Raw): 'table' | 'figure' | undefined {
  if (raw.from_table !== true) return undefined;
  return /^f/i.test(titleLabel(text(raw.anchor) ?? '') ?? '') ? 'figure' : 'table';
}

/** The number a table's or figure's title opens with ("Table 2"), as the backend's `title_label` finds it. */
function titleLabel(title: string): string | undefined {
  return title.match(/^\W*((?:Table|Figure|Exhibit|Chart)\s+[A-Z]?[\d.]*\d[a-z]?)/i)?.[1];
}

/** The card's fields, as the Map tab's card shows them. */
function itemOf(raw: Raw, layer: Layer): PlanItem {
  const item: PlanItem = { id: raw.id as string, kind: KINDS[layer], text: text(raw.text) ?? '' };
  const section = text(raw.section);
  if (section) item.section = section;
  const because = (raw.because ?? null) as Raw | null;
  if (because && text(because.reason)) {
    item.because = text(because.reason);
    item.basis = text(because.basis);
  }
  const derived = (raw.derived ?? null) as Raw | null;
  if (derived && text(derived.method)) item.from = `Derived: ${derived.method} over ${ids(derived.data).join(', ')}`;
  else if (text(raw.cited)) item.from = `Cited: ${raw.cited}`;
  return item;
}

/** How many claims deep each claim rests: 0 for one that rests on facts alone. A cycle stops counting. */
function claimDepths(raws: [Raw, Layer][], links: GraphLink[]): Map<string, number> {
  const claims = new Set(raws.filter(([, l]) => l === 'C').map(([r]) => r.id as string));
  const under = new Map<string, string[]>();
  for (const l of links)
    if (claims.has(l.source) && claims.has(l.target)) under.set(l.source, [...(under.get(l.source) ?? []), l.target]);
  const depth = new Map<string, number>();
  const visit = (id: string, path: Set<string>): number => {
    if (depth.has(id)) return depth.get(id)!;
    if (path.has(id)) return 0;
    path.add(id);
    const d = Math.max(-1, ...(under.get(id) ?? []).map((t) => visit(t, path))) + 1;
    path.delete(id);
    depth.set(id, d);
    return d;
  };
  for (const id of claims) visit(id, new Set());
  return depth;
}

/** Everything an item rests on, and everything that rests on it, all the way: the item included. */
export function chainOf(graph: MapGraph, id: string): Set<string> {
  return new Set([...reach(graph, id, 'down'), ...reach(graph, id, 'up')]);
}

/**
 * The links on an item's chain: those on a path from what rests on it, through it,
 * down to its evidence. A link from something above it straight to something
 * below it skips the item, so it isn't one.
 */
export function chainLinks(graph: MapGraph, id: string): Set<string> {
  const down = reach(graph, id, 'down');
  const up = reach(graph, id, 'up');
  const within = (set: Set<string>, l: GraphLink) => set.has(l.source) && set.has(l.target);
  return new Set(graph.links.filter((l) => within(down, l) || within(up, l)).map((l) => l.id));
}

/** The item and every item it reaches following links down to the evidence, or up to the conclusions. */
function reach(graph: MapGraph, id: string, way: 'down' | 'up'): Set<string> {
  const [from, to] = way === 'down' ? (['source', 'target'] as const) : (['target', 'source'] as const);
  const seen = new Set([id]);
  const queue = [id];
  while (queue.length) {
    const at = queue.shift()!;
    for (const l of graph.links) {
      if (l[from] === at && !seen.has(l[to])) {
        seen.add(l[to]);
        queue.push(l[to]);
      }
    }
  }
  return seen;
}

/** Only these items and the links between them, with the columns left empty closed up. */
export function subgraph(graph: MapGraph, ids: Set<string>): MapGraph {
  const nodes = graph.nodes.filter((n) => ids.has(n.id));
  const used = [...new Set(nodes.map((n) => n.column))].sort((a, b) => a - b);
  return {
    nodes: nodes.map((n) => ({ ...n, column: used.indexOf(n.column) })),
    links: graph.links.filter((l) => ids.has(l.source) && ids.has(l.target)),
  };
}

/** What an item rests on, and what rests on it, one step away. */
export function neighboursOf(graph: MapGraph, id: string): { restsOn: string[]; supports: string[] } {
  return {
    restsOn: graph.links.filter((l) => l.source === id).map((l) => l.target),
    supports: graph.links.filter((l) => l.target === id).map((l) => l.source),
  };
}

/**
 * Where the map's reasoning is thin, by item: a conclusion that rests on nothing,
 * one the report never says why it follows, a fact nothing rests on, and a
 * recommendation no fact holds up.
 */
export function weakSpots(graph: MapGraph): Map<string, string[]> {
  const spots = new Map<string, string[]>();
  const add = (id: string, why: string) => spots.set(id, [...(spots.get(id) ?? []), why]);
  const layer = new Map(graph.nodes.map((n) => [n.id, n.layer]));
  for (const n of graph.nodes) {
    const { restsOn, supports } = neighboursOf(graph, n.id);
    if (n.layer === 'R' || n.layer === 'C') {
      if (!restsOn.length) add(n.id, 'Rests on nothing in the map.');
      if (n.item.basis === 'not explicit') add(n.id, "The report doesn't say why it follows.");
    }
    if (n.layer === 'F' && !supports.length) add(n.id, 'Nothing in the map rests on it.');
    if (n.layer === 'R' && restsOn.length && ![...reach(graph, n.id, 'down')].some((id) => layer.get(id) === 'F'))
      add(n.id, 'No fact holds it up: its chain reaches no evidence.');
  }
  return spots;
}

/** The items an id or words name: an exact id, else every item whose text has all the words. */
export function findItems(graph: MapGraph, query: string): string[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const exact = graph.nodes.find((n) => n.id.toLowerCase() === q);
  if (exact) return [exact.id];
  const words = q.split(/\s+/);
  return graph.nodes
    .filter((n) => {
      const haystack = `${n.item.text} ${n.item.section ?? ''} ${n.tag ?? ''}`.toLowerCase();
      return words.every((w) => haystack.includes(w));
    })
    .map((n) => n.id);
}

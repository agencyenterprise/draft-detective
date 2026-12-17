/**
 * Opening a map item in the reasoning map's graph from anywhere on the page: a
 * pill's card asks for it, the page moves to the map step, and the graph opens
 * on that item's chain alone.
 */

import { createContext, useContext } from 'react';

/** The item the graph should open on. `seq` tells a new request from one already shown. */
export interface GraphFocus {
  id: string;
  seq: number;
}

/** What the graph shows: one item's chain alone, if any, and the item whose card is open. */
export interface GraphView {
  isolated: string | null;
  selected: string | null;
  /** The request it opened on, so asking again for the same item draws it afresh. */
  seq?: number;
}

export const WHOLE_MAP: GraphView = { isolated: null, selected: null };

/** The view a request opens: the item's chain alone, its card open. */
export function viewOf(focus: GraphFocus | null): GraphView {
  return focus ? { isolated: focus.id, selected: focus.id, seq: focus.seq } : WHOLE_MAP;
}

export interface GraphLink {
  /** Opens an item in the graph; null when the run has no graph to open yet. */
  open: ((id: string) => void) | null;
  focus: GraphFocus | null;
}

const GraphLinkContext = createContext<GraphLink>({ open: null, focus: null });

export const GraphLinkProvider = GraphLinkContext.Provider;

export function useGraphLink(): GraphLink {
  return useContext(GraphLinkContext);
}

/** The ids the graph draws: recommendations, claims, facts and data, not the plan's argument checks. */
export const IN_GRAPH = /^[RCFD]\d+$/;

/** Where the graph sits on the page. */
export const MAP_GRAPH_ID = 'map-graph';

/** Scrolls the graph fully into view, once the page has drawn it. */
export function scrollToGraph(): void {
  requestAnimationFrame(() =>
    requestAnimationFrame(() =>
      document.getElementById(MAP_GRAPH_ID)?.scrollIntoView({ block: 'end', behavior: 'smooth' }),
    ),
  );
}

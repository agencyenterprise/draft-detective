'use client';

import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import dynamic from 'next/dynamic';
import { useState } from 'react';
import { MAP_GRAPH_ID, scrollToGraph, useGraphLink, viewOf } from './graph-link';
import type { FileLink } from './live-report-state';
import { MAP_JSON } from './reasoning-map';
import { Doc } from './step-parts';

// The graph library loads only when the Graph tab opens.
const MapGraphView = dynamic(() => import('./map-graph-view').then((m) => m.MapGraphView), {
  ssr: false,
  // As tall as the graph, so opening the tab scrolls to where the graph will be.
  loading: () => <p className="text-muted-foreground h-[calc(100dvh-14rem)] min-h-[480px] text-sm">Drawing the map…</p>,
});

interface MapViewProps {
  markdown: string;
  json: string | null;
  onFileLink: (link: FileLink) => void;
}

/** The reasoning map as the user reads it, with tabs for it as a graph and for the JSON it is rendered from. */
export function MapView({ markdown, json, onFileLink }: MapViewProps) {
  // A pill asking for an item in the graph opens the Graph tab, once per request.
  const { focus } = useGraphLink();
  const [tab, setTab] = useState(focus ? 'graph' : 'map');
  // The graph's view lives here, not in the graph, which unmounts with its tab:
  // coming back to the tab finds it as it was left, and a request applies once.
  const [graphView, setGraphView] = useState(() => viewOf(focus));
  const [shownFocus, setShownFocus] = useState(focus?.seq);
  if (focus && focus.seq !== shownFocus) {
    setShownFocus(focus.seq);
    setTab('graph');
    setGraphView(viewOf(focus));
  }
  const map = <Doc markdown={markdown} onFileLink={onFileLink} />;
  if (!json) return map;
  // The graph is as tall as the screen allows: bring all of it into view when its tab opens.
  const onTab = (next: string) => {
    setTab(next);
    if (next === 'graph') scrollToGraph();
  };
  return (
    <Tabs value={tab} onValueChange={onTab}>
      <TabsList>
        <TabsTrigger value="map">Map</TabsTrigger>
        <TabsTrigger value="graph">Graph</TabsTrigger>
        <TabsTrigger value="json">JSON</TabsTrigger>
      </TabsList>
      <TabsContent value="map">{map}</TabsContent>
      <TabsContent value="graph" id={MAP_GRAPH_ID} className="scroll-mb-8">
        <MapGraphView json={json} view={graphView} onView={setGraphView} />
      </TabsContent>
      <TabsContent value="json">
        <p className="text-muted-foreground mb-2 text-sm">
          <code>{MAP_JSON}</code>, as the mapper wrote it, with the lines code found for each anchor.
        </p>
        <pre className="bg-muted max-h-[70vh] overflow-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap">
          {json}
        </pre>
      </TabsContent>
    </Tabs>
  );
}

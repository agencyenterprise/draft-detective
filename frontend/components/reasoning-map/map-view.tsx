'use client';

import { TabLoading } from '@/components/results/tab-status';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import dynamic from 'next/dynamic';
import { useState } from 'react';
import { MAP_GRAPH_ID, scrollToGraph, useGraphLink, viewOf } from './graph-link';
import { MAP_JSON } from './items';
import { MapMarkdown } from './map-markdown';

// The graph library loads only when the Graph tab opens.
const MapGraphView = dynamic(() => import('./map-graph-view').then((m) => m.MapGraphView), {
  ssr: false,
  loading: () => <TabLoading label="Drawing the map…" />,
});

interface MapViewProps {
  markdown: string;
  json: string | null;
  projectLayout?: boolean;
}

/** The reasoning map as the user reads it, with tabs for it as a graph and for the JSON it is rendered from. */
export function MapView({ markdown, json, projectLayout }: MapViewProps) {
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
  const map = (
    <div className="mx-auto w-full max-w-4xl">
      <MapMarkdown markdown={markdown} />
    </div>
  );
  if (!json) return map;
  // The graph is as tall as the screen allows: bring all of it into view when its tab opens.
  const onTab = (next: string) => {
    setTab(next);
    if (next === 'graph') scrollToGraph();
  };
  const readingPane = projectLayout ? 'min-h-0 overflow-y-auto px-4 py-3 md:px-8' : '';
  return (
    <Tabs value={tab} onValueChange={onTab} className={projectLayout ? 'min-h-0 flex-1 gap-0' : undefined}>
      <TabsList className={projectLayout ? 'mx-3 my-2 shrink-0' : undefined}>
        <TabsTrigger value="map">Map</TabsTrigger>
        <TabsTrigger value="graph">Graph</TabsTrigger>
        <TabsTrigger value="json">JSON</TabsTrigger>
      </TabsList>
      <TabsContent value="map" className={readingPane}>
        {map}
      </TabsContent>
      <TabsContent value="graph" id={MAP_GRAPH_ID} className={projectLayout ? 'min-h-0 overflow-auto' : 'scroll-mb-8'}>
        <div
          className={
            projectLayout
              ? '@container/graph h-full min-h-80 overflow-hidden border-t'
              : '@container/graph ml-[calc(50%-50cqw+1.5rem)] h-[calc(100dvh-14rem)] min-h-[480px] w-[calc(100cqw-3rem)] overflow-hidden rounded-md border'
          }
        >
          <MapGraphView json={json} view={graphView} onView={setGraphView} />
        </div>
      </TabsContent>
      <TabsContent value="json" className={readingPane}>
        <div className="mx-auto w-full max-w-4xl">
          <p className="text-muted-foreground mb-2 text-sm">
            <code>{MAP_JSON}</code>, as the mapper wrote it, with the lines code found for each anchor.
          </p>
          <pre className="bg-muted rounded-md p-4 font-mono text-xs leading-relaxed wrap-anywhere whitespace-pre-wrap">
            {json}
          </pre>
        </div>
      </TabsContent>
    </Tabs>
  );
}

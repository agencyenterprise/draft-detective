'use client';

import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import type { FileLink } from './live-report-state';
import { MAP_JSON } from './reasoning-map';
import { Doc } from './step-parts';

interface MapViewProps {
  markdown: string;
  json: string | null;
  onFileLink: (link: FileLink) => void;
}

/** The reasoning map as the user reads it, with a tab for the JSON it is rendered from. */
export function MapView({ markdown, json, onFileLink }: MapViewProps) {
  const map = <Doc markdown={markdown} onFileLink={onFileLink} />;
  if (!json) return map;
  return (
    <Tabs defaultValue="map">
      <TabsList>
        <TabsTrigger value="map">Map</TabsTrigger>
        <TabsTrigger value="json">JSON</TabsTrigger>
      </TabsList>
      <TabsContent value="map">{map}</TabsContent>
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

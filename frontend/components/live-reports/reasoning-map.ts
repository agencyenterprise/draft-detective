/**
 * The reasoning map's files as the page reads them: the map's items by id, the
 * ids a model may wrap in anchors or links, and what the map's checks raised.
 */

import type { RunFile } from './live-report-state';

/**
 * The skill writes ids as plain text, but a model sometimes wraps them in HTML
 * anchors and Markdown links (`<a id="f1"></a>**F1.**`, `[F1](#f1)`): unwrap them,
 * so the page still finds the items.
 */
export function plainIds(markdown: string): string {
  return markdown.replace(/<a id="[^"]*"><\/a>\s*/g, '').replace(/\[([RCFDA]\d{1,2})\]\(#[^)]*\)/g, '$1');
}

/** Each item of the reasoning map by id: its own text, without its links. */
export function mapItemTexts(map: string | undefined): Record<string, string> {
  const texts: Record<string, string> = {};
  for (const [, id, rest] of plainIds(map ?? '').matchAll(/^- \*\*([RCFD]\d+)\b[^*]*\*\*\s*(.*)$/gm)) {
    texts[id] = rest.replace(ITEM_LINKS, '').trim();
  }
  return texts;
}

/** Where an item's own text ends and its links begin: after a sentence, what it rests on, why, where it's from. */
export const ITEM_LINKS = /(?<=[."”)])\s+(?:Rests on|Because:|Derived:|Cited:|Supports|From:)[\s\S]*$/;

/** Where the checks of the map write: one findings file per check, and the mapper's decisions. */
export const MAP_DECISIONS = 'map-checks/decisions.md';

/**
 * What the checks raised about the map, for the user to read before approving
 * it: the mapper's decision on each finding, and each check's findings, by the
 * item checked (the map as a whole last).
 */
export function mapChecks(files: RunFile[]): { decisions: string | null; findings: RunFile[] } {
  const findings = files
    .filter((f) => f.name.startsWith('map-checks/') && f.name !== MAP_DECISIONS)
    .sort((a, b) => checkOrder(a.name) - checkOrder(b.name) || a.name.localeCompare(b.name, 'en', { numeric: true }));
  return { decisions: files.find((f) => f.name === MAP_DECISIONS)?.content ?? null, findings };
}

/** Recommendations first, then claims, then the map as a whole. */
function checkOrder(name: string): number {
  const kind = name.replace('map-checks/', '')[0];
  return kind === 'R' ? 0 : kind === 'C' ? 1 : 2;
}

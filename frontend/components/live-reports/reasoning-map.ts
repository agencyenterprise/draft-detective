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
  return markdown.replace(/<a id="[^"]*"><\/a>\s*/g, '').replace(/\[([RCFDA]\d+)\]\(#[^)]*\)/g, '$1');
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
export const ITEM_LINKS = /(?<=[."”)?!])\s+(?:Rests on|Because:|Derived:|Cited:|Supports|From:)[\s\S]*$/;

/** The map as the mapper writes it; `reasoning-map.md` is rendered from it. */
export const MAP_JSON = 'reasoning-map.json';

/**
 * The map's JSON as it stands, indented for reading, or null when the run has none
 * (maps drafted before the JSON existed). JSON that doesn't parse is shown as written,
 * so a map the mapper is still fixing can be read too.
 */
export function mapJson(files: RunFile[]): string | null {
  const raw = files.find((f) => f.name === MAP_JSON)?.content;
  if (!raw?.trim()) return null;
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
}

/** Where the checks of the map write: one findings file per check, and the mapper's decisions. */
export const MAP_DECISIONS = 'map-checks/decisions.md';

/**
 * What the checks raised about the map, for the user to read before approving
 * it: the mapper's decision on each finding, and each check's findings, by the
 * item checked (the map as a whole last).
 *
 * Only the checks of the current mapping pass count: one written before `since`
 * (when the intake the map is built from was last written) checked an earlier
 * map. A map edited on request after its checks keeps them, since its intake
 * didn't change. Times are ISO 8601 in UTC, so they compare as text.
 */
export function mapChecks(files: RunFile[], since = ''): { decisions: string | null; findings: RunFile[] } {
  const current = files.filter((f) => f.name.startsWith('map-checks/') && !(since > (f.modified_at ?? '')));
  const findings = current
    .filter((f) => f.name !== MAP_DECISIONS)
    .sort((a, b) => checkOrder(a.name) - checkOrder(b.name) || a.name.localeCompare(b.name, 'en', { numeric: true }));
  return { decisions: current.find((f) => f.name === MAP_DECISIONS)?.content ?? null, findings };
}

/** Recommendations first, then claims, then the map as a whole. */
function checkOrder(name: string): number {
  const kind = name.replace('map-checks/', '')[0];
  return kind === 'R' ? 0 : kind === 'C' ? 1 : 2;
}

/**
 * The reasoning map's files as the page reads them: the map's items by id, the
 * ids a model may wrap in anchors or links, the JSON it is rendered from, and
 * whether its checks have finished.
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

/** Where the mapper records its decisions on the checks' findings, the last thing a checked map gets. */
export const MAP_DECISIONS = 'map-checks/decisions.md';

/**
 * Whether the checks of the current mapping pass have finished: the mapper writes
 * its decisions on their findings last. Decisions written before `since` (when the
 * intake the map is built from was last written) were on an earlier map. A map
 * edited on request after its checks stays checked, since its intake didn't
 * change. Times are ISO 8601 in UTC, so they compare as text.
 */
export function mapChecked(files: RunFile[], since = ''): boolean {
  const decisions = files.find((f) => f.name === MAP_DECISIONS);
  return decisions !== undefined && !(since > (decisions.modified_at ?? ''));
}

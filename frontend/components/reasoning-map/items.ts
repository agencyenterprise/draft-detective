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

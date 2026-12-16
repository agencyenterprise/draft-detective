/**
 * What the ids and citations in a live report's files stand for: each plan item
 * (R1, C2, F3, D1, A1) with its reason and where it comes from, and each source
 * a document cites ([S3] in the brief and change plan, [3] in the addendum).
 * The page turns them into pills that open a short reference card.
 */

import type { Element, ElementContent, Root, RootContent } from 'hast';
import { plainIds } from './reasoning-map';

export interface PlanItem {
  id: string;
  kind: string;
  text: string;
  /** Why a claim or recommendation follows, and how explicit the report is about it. */
  because?: string;
  basis?: string;
  /** Where a fact comes from: "Derived: …" or "Cited: …". */
  from?: string;
  /** For an argument check: the item it tests and the premise. */
  target?: string;
  premise?: string;
  /** For a map item: the section of the report it comes from. */
  section?: string;
}

const KINDS: Record<string, string> = {
  R: 'Recommendation',
  C: 'Claim',
  F: 'Fact',
  D: 'Data',
  A: 'Argument check',
};

/**
 * The links after an item's own text. Each starts a new sentence, so a word like
 * "Supports" inside the item itself is left alone.
 */
const LINKS = /(?<=[.")”?!])\s+(Rests on|Because:|Derived:|Cited:|Supports|The report concedes:)\s+/;

/** Every item of the plan, by id: its text and its links. */
export function planCatalog(plan: string | undefined): Record<string, PlanItem> {
  const items: Record<string, PlanItem> = {};
  for (const line of plainIds(plan ?? '').split('\n')) {
    const match = line.match(/^- \*\*([RCFDA]\d+)\b([^*]*)\*\*\s*(.*)$/);
    if (!match) continue;
    const [, id, label, rest] = match;
    const parts = ` ${rest}`.split(LINKS);
    const fields: Record<string, string> = {};
    for (let i = 1; i < parts.length; i += 2) fields[parts[i]] = parts[i + 1].trim().replace(/\.$/, '');
    const item: PlanItem = { id, kind: KINDS[id[0]], text: parts[0].trim() };
    // A map item's label is its section: "**F1 (Results).**". Maps from before the JSON
    // also gave the lines, which mean nothing to a reader.
    const section = id.startsWith('A') ? null : label.match(/^\s*\((.+?)(?:;\s*lines?\s[^)]*)?\)\s*\.?\s*$/);
    // An older map's data source had its lines alone in its label ("**D1 (lines 3–4).**").
    if (section && !/^lines?\s/.test(section[1])) item.section = section[1].trim();
    const because = fields['Because:'];
    if (because) {
      const basis = because.match(/\((stated[^)]*|inferred|not explicit)\)\s*$/);
      item.because = basis ? because.slice(0, basis.index).trim() : because;
      if (basis) item.basis = basis[1];
    }
    if (fields['Derived:']) item.from = `Derived: ${fields['Derived:']}`;
    if (fields['Cited:']) item.from = `Cited: ${fields['Cited:']}`;
    const target = id.startsWith('A') ? label.match(/\(on ([RC]\d+)['’]s premise that (.*)\)\s*\.?\s*$/) : null;
    if (target) {
      item.target = target[1];
      item.premise = target[2].trim();
    }
    items[id] = item;
  }
  return items;
}

/**
 * A document's own source list, by the label its text cites: "S3" for the
 * brief's `- **[S3]** …`, "3" for the addendum's `3. …`.
 */
export function sourceList(markdown: string | undefined): Record<string, string> {
  const section = markdown?.match(/^## Sources\s*\n([\s\S]*?)(?=^## |(?![\s\S]))/m)?.[1] ?? '';
  const sources: Record<string, string> = {};
  for (const line of section.split('\n')) {
    const cited = line.match(/^- \*\*\[(S\d+)\]\*\*\s*(.+)$/) ?? line.match(/^(\d+)\.\s+(.+)$/);
    if (cited) sources[cited[1]] = cited[2].replace(/\*/g, '').trim();
  }
  return sources;
}

export interface References {
  items: Record<string, PlanItem>;
  sources: Record<string, string>;
}

/** The element a reference becomes; the page renders it as a pill. */
export const PILL = 'ref-pill';

const ID = /\b([RCFDA]\d+)\b/g;
const CITATION = /\[(S?\d{1,3})\]/g;
const SKIP = new Set(['code', 'pre', 'a', 'button']);

/**
 * A rehype plugin: ids and citations in the text become pill elements, when they
 * name an item or a source this document knows. A document's own source list
 * keeps its labels as text.
 */
export function rehypeReferences(refs: References) {
  return () => (tree: Root) => {
    walk(tree, refs);
  };
}

function walk(parent: Root | Element, refs: References) {
  let afterSourcesHeading = false;
  parent.children = parent.children.flatMap((child): RootContent[] => {
    if (child.type === 'element') {
      const isSourceList = afterSourcesHeading && (child.tagName === 'ul' || child.tagName === 'ol');
      if (/^h[1-6]$/.test(child.tagName)) afterSourcesHeading = textOf(child).trim() === 'Sources';
      if (!SKIP.has(child.tagName) && !isSourceList) walk(child, refs);
      return [child];
    }
    if (child.type === 'text') return split(child.value, refs);
    return [child];
  }) as never;
}

function split(text: string, refs: References): ElementContent[] {
  const found: { index: number; length: number; ref: string; kind: 'item' | 'source' }[] = [];
  for (const match of text.matchAll(ID)) {
    if (refs.items[match[1]]) found.push({ index: match.index, length: match[0].length, ref: match[1], kind: 'item' });
  }
  for (const match of text.matchAll(CITATION)) {
    if (refs.sources[match[1]])
      found.push({ index: match.index, length: match[0].length, ref: match[1], kind: 'source' });
  }
  if (!found.length) return [{ type: 'text', value: text }];
  found.sort((a, b) => a.index - b.index);
  const out: ElementContent[] = [];
  let last = 0;
  for (const hit of found) {
    if (hit.index < last) continue;
    if (hit.index > last) out.push({ type: 'text', value: text.slice(last, hit.index) });
    out.push({
      type: 'element',
      tagName: PILL,
      properties: { dataRef: hit.ref, dataKind: hit.kind },
      children: [{ type: 'text', value: hit.ref }],
    });
    last = hit.index + hit.length;
  }
  if (last < text.length) out.push({ type: 'text', value: text.slice(last) });
  return out;
}

/**
 * A citation split into text and links. A URL runs to the next space or angle
 * bracket (a Markdown autolink is `<https://…>`); punctuation
 * that ends the sentence, and a closing parenthesis with no opening one in the
 * URL, are left out of the link.
 */
export function linkParts(citation: string): { text: string; href?: string }[] {
  const parts: { text: string; href?: string }[] = [];
  let last = 0;
  for (const match of citation.matchAll(/https?:\/\/[^\s<>]+/g)) {
    let url = match[0];
    for (;;) {
      const trimmed = url.replace(/[.,;:!?'"”’]$/, '');
      const unbalanced = trimmed.endsWith(')') && count(trimmed, '(') < count(trimmed, ')');
      const next = unbalanced ? trimmed.slice(0, -1) : trimmed;
      if (next === url) break;
      url = next;
    }
    if (match.index > last) parts.push({ text: citation.slice(last, match.index) });
    parts.push({ text: url, href: url });
    last = match.index + url.length;
  }
  if (last < citation.length) parts.push({ text: citation.slice(last) });
  return parts;
}

function count(text: string, char: string): number {
  return text.split(char).length - 1;
}

function textOf(node: Element | ElementContent): string {
  if (node.type === 'text') return node.value;
  if (node.type === 'element') return node.children.map(textOf).join('');
  return '';
}

import type { Element, Root } from 'hast';
import { describe, expect, it } from 'vitest';
import { linkParts, PILL, planCatalog, rehypeReferences, sourceList } from './references';

const PLAN = `## Recommendations

- **R1 (Summary).** Fund office conversions. Rests on C1. Because: the city wants downtown occupied (inferred).

## Claims

- **C1 (Summary).** Vacancy will stay high. Rests on F1. Because: demand follows remote work (stated, p. 4). Supports R1.

## Facts to check

- **F1 (Section 1).** Vacancy was 17 percent in 2024 Q4. Derived: average over D1. Supports C1.

## Argument checks

- **A1 (on C1's premise that survey answers (self-reported) reflect behaviour).** Look for validation studies. The report concedes: "a proxy" (p. 9).`;

describe('planCatalog', () => {
  it('reads each item with its reason, where it comes from and what it tests', () => {
    const items = planCatalog(PLAN);
    expect(Object.keys(items)).toEqual(['R1', 'C1', 'F1', 'A1']);
    expect(items.R1).toMatchObject({
      kind: 'Recommendation',
      text: 'Fund office conversions.',
      because: 'the city wants downtown occupied',
      basis: 'inferred',
    });
    expect(items.C1).toMatchObject({ because: 'demand follows remote work', basis: 'stated, p. 4' });
    expect(items.F1).toMatchObject({ text: 'Vacancy was 17 percent in 2024 Q4.', from: 'Derived: average over D1' });
    expect(items.A1).toMatchObject({
      target: 'C1',
      premise: 'survey answers (self-reported) reflect behaviour',
      text: 'Look for validation studies.',
    });
  });

  it('keeps a word like "Supports" that is part of the item itself', () => {
    const items = planCatalog('- **R1 (S).** Supports for renters should grow. Rests on C1.');
    expect(items.R1.text).toBe('Supports for renters should grow.');
  });

  it("gives a map item the section its label names, without an older map's lines", () => {
    const items = planCatalog(
      [
        '- **F1 (Table 2. Rent Burden by Region).** Rents rose. (Summary of Table 2.) Derived: x over D1.',
        '- **C1 (Conclusions; lines 19–20).** Housing is unaffordable. Rests on F1.',
        '- **D1.** The survey. Supports F1.',
        '- **D2 (lines 3–4).** The panel. Supports F1.',
        "- **A1 (on C1's premise that rents matter).** Look for studies.",
      ].join('\n'),
    );
    expect(items.F1.section).toBe('Table 2. Rent Burden by Region');
    expect(items.C1.section).toBe('Conclusions');
    expect(items.D1.section).toBeUndefined();
    expect(items.D2.section).toBeUndefined();
    expect(items.A1.section).toBeUndefined();
  });

  it('is empty without a plan', () => {
    expect(planCatalog(undefined)).toEqual({});
  });
});

describe('sourceList', () => {
  it("reads the brief's [S…] list and the addendum's numbered one", () => {
    expect(sourceList('## Sources\n\n- **[S1]** A. Author, *Title*, 2026. https://a.example/x\n')).toEqual({
      S1: 'A. Author, Title, 2026. https://a.example/x',
    });
    expect(sourceList('Text [1].\n\n## Sources\n\n1. B. Author, Report, 2026.\n2. C. Author, Note.')).toEqual({
      '1': 'B. Author, Report, 2026.',
      '2': 'C. Author, Note.',
    });
  });
});

const text = (value: string) => ({ type: 'text' as const, value });
const el = (tagName: string, ...children: Element['children']): Element => ({
  type: 'element',
  tagName,
  properties: {},
  children,
});

function pills(tree: Root): string[] {
  const found: string[] = [];
  const visit = (node: Root | Element) =>
    node.children.forEach((child) => {
      if (child.type !== 'element') return;
      if (child.tagName === PILL) found.push(`${child.properties.dataKind}:${child.properties.dataRef}`);
      else visit(child);
    });
  visit(tree);
  return found;
}

describe('rehypeReferences', () => {
  const refs = { items: planCatalog(PLAN), sources: { S1: 'A source.', S2: 'Another.' } };
  const run = (tree: Root) => {
    rehypeReferences(refs)()(tree);
    return tree;
  };

  it('turns known ids and citations into pills, and keeps the text around them', () => {
    const tree = run({ type: 'root', children: [el('p', text('C1 rests on F1 and X9 [S1] [S9].'))] });
    expect(pills(tree)).toEqual(['item:C1', 'item:F1', 'source:S1']);
    const paragraph = tree.children[0] as Element;
    expect(
      paragraph.children
        .map((c) =>
          c.type === 'text'
            ? c.value
            : `<${(c as Element).children[0].type === 'text' ? ((c as Element).children[0] as { value: string }).value : ''}>`,
        )
        .join(''),
    ).toBe('<C1> rests on <F1> and X9 <S1> [S9].');
  });

  it('leaves code, links and the source list itself alone', () => {
    const tree = run({
      type: 'root',
      children: [
        el('p', el('code', text('C1')), el('a', text('F1'))),
        el('h2', text('Sources')),
        el('ul', el('li', el('strong', text('[S1]')), text(' A source.'))),
        el('p', text('Then R1.')),
      ],
    });
    expect(pills(tree)).toEqual(['item:R1']);
  });
});

describe('linkParts', () => {
  const hrefs = (citation: string) => linkParts(citation).flatMap((part) => (part.href ? [part.href] : []));

  it('keeps the URL whole, leaving out the punctuation that ends the sentence', () => {
    expect(hrefs('A. Author, 2026. https://example.org/a;b.')).toEqual(['https://example.org/a;b']);
    expect(hrefs('See https://en.wikipedia.org/wiki/Remote_work_(disambiguation).')).toEqual([
      'https://en.wikipedia.org/wiki/Remote_work_(disambiguation)',
    ]);
  });

  it('stops at the angle brackets of a Markdown autolink', () => {
    expect(hrefs('A. Author, 2026. <https://example.org/report>')).toEqual(['https://example.org/report']);
  });

  it('leaves out a closing parenthesis that belongs to the prose', () => {
    expect(hrefs('(at https://example.org/x)')).toEqual(['https://example.org/x']);
  });

  it('keeps the text around the links', () => {
    expect(
      linkParts('Two: https://a.example/1 ; https://b.example/2')
        .map((p) => p.text)
        .join(''),
    ).toBe('Two: https://a.example/1 ; https://b.example/2');
  });
});

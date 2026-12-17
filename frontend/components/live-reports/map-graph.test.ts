import { describe, expect, it } from 'vitest';
import {
  chainLinks,
  chainOf,
  findItems,
  mapGraph,
  neighboursOf,
  subgraph,
  weakSpots,
  type MapGraph,
} from './map-graph';
import {
  frameFor,
  layoutGraph,
  marginsFor,
  NODE_HEIGHT,
  NODE_WIDTH,
  orderColumns,
  READABLE_ZOOM,
  spread,
} from './map-graph-layout';

const because = (basis: string) => ({ reason: 'it follows', basis });

const MAP = {
  report: 'report.md',
  data: [{ id: 'D1', text: 'A survey of 400 firms.' }],
  facts: [
    {
      id: 'F1',
      text: 'Costs rose 40%.',
      section: 'Results',
      anchor: 'x',
      derived: { method: 'regression', data: ['D1'] },
    },
    { id: 'F2', text: 'Table 2 lists prices.', section: 'Results', anchor: 'y', kind: 'table', label: 'Table 2' },
    { id: 'F3', text: 'Nobody uses this.', section: 'Annex', anchor: 'z', cited: 'Smith 2020' },
  ],
  claims: [
    {
      id: 'C1',
      text: 'Costs are rising.',
      section: 'Results',
      anchor: 'a',
      rests_on: ['F1', 'F2'],
      because: because('stated'),
    },
    {
      id: 'C2',
      text: 'Rising costs hurt.',
      section: 'Discussion',
      anchor: 'b',
      rests_on: ['C1'],
      because: because('not explicit'),
    },
    {
      id: 'C3',
      text: 'Out of thin air.',
      section: 'Discussion',
      anchor: 'c',
      rests_on: [],
      because: because('inferred'),
    },
  ],
  recommendations: [
    {
      id: 'R1',
      text: 'Cut costs.',
      section: 'Recs',
      anchor: 'd',
      rests_on: ['C2', 'F9'],
      because: because('inferred'),
    },
    { id: 'R2', text: 'Act now.', section: 'Recs', anchor: 'e', rests_on: ['C3'], because: because('stated') },
  ],
};

const graph = () => mapGraph(JSON.stringify(MAP)) as MapGraph;

describe('mapGraph', () => {
  it('links each item to what it rests on, with the basis of its reason', () => {
    const links = Object.fromEntries(graph().links.map((l) => [l.id, l.kind]));
    expect(links).toEqual({
      'R1->C2': 'inferred',
      'R2->C3': 'stated',
      'C1->F1': 'stated',
      'C1->F2': 'stated',
      'C2->C1': 'not explicit',
      'F1->D1': 'derived',
    });
  });

  it('puts recommendations first, a claim another claim rests on to its right, then facts and data', () => {
    // C2 rests on C1, so C1 sits nearer the evidence; C3 rests on nothing.
    const columns = Object.fromEntries(graph().nodes.map((n) => [n.id, n.column]));
    expect(columns).toMatchObject({ R1: 0, C2: 1, C1: 2, C3: 2, F1: 3, D1: 4 });
  });

  it('gives the card what the Map tab shows', () => {
    const byId = Object.fromEntries(graph().nodes.map((n) => [n.id, n]));
    expect(byId.F1.item).toMatchObject({ kind: 'Fact', section: 'Results', from: 'Derived: regression over D1' });
    expect(byId.F3.item.from).toBe('Cited: Smith 2020');
    expect(byId.C2.item).toMatchObject({ because: 'it follows', basis: 'not explicit' });
    expect(byId.F2.tag).toBe('Table 2');
  });

  it('tags a table or figure fact from a map written before `kind`', () => {
    const legacy = {
      facts: [
        { id: 'F1', from_table: true, anchor: 'Table 3. Prices by city' },
        { id: 'F2', from_table: true, anchor: 'Figure 1: Ridership' },
        { id: 'F3', from_table: true, anchor: 'Prices by city' },
        { id: 'F4', from_table: false, anchor: 'Table 3. Prices by city' },
      ],
    };
    const tags = Object.fromEntries(mapGraph(JSON.stringify(legacy))!.nodes.map((n) => [n.id, n.tag]));
    expect(tags).toEqual({ F1: 'Table 3', F2: 'Figure 1', F3: 'Table', F4: undefined });
  });

  it('survives a claim cycle', () => {
    const cyclic = {
      claims: [
        { id: 'C1', rests_on: ['C2'] },
        { id: 'C2', rests_on: ['C1'] },
      ],
    };
    expect(mapGraph(JSON.stringify(cyclic))?.nodes.map((n) => n.id)).toEqual(['C1', 'C2']);
  });

  it('has no graph for JSON that is missing, broken or empty', () => {
    expect(mapGraph(null)).toBeNull();
    expect(mapGraph('{"facts": [')).toBeNull();
    expect(mapGraph('{"report": "r.md"}')).toBeNull();
  });
});

describe('chainOf', () => {
  it('follows an item down to its evidence and up to what rests on it', () => {
    expect([...chainOf(graph(), 'C1')].sort()).toEqual(['C1', 'C2', 'D1', 'F1', 'F2', 'R1']);
    expect([...chainOf(graph(), 'R2')].sort()).toEqual(['C3', 'R2']);
  });
});

describe('neighboursOf', () => {
  it('names one step each way', () => {
    expect(neighboursOf(graph(), 'C1')).toEqual({ restsOn: ['F1', 'F2'], supports: ['C2'] });
  });
});

describe('weakSpots', () => {
  it('finds bare conclusions, unexplained reasons, unused facts and recommendations with no evidence', () => {
    const spots = weakSpots(graph());
    expect([...spots.keys()].sort()).toEqual(['C2', 'C3', 'F3', 'R2']);
    expect(spots.get('C3')).toEqual(['Rests on nothing in the map.']);
    expect(spots.get('C2')).toEqual(["The report doesn't say why it follows."]);
    expect(spots.get('F3')).toEqual(['Nothing in the map rests on it.']);
    expect(spots.get('R2')).toEqual(['No fact holds it up: its chain reaches no evidence.']);
  });
});

describe('findItems', () => {
  it('finds an id exactly, else every item with all the words', () => {
    expect(findItems(graph(), 'c2')).toEqual(['C2']);
    expect(findItems(graph(), 'costs')).toEqual(['R1', 'C1', 'C2', 'F1']);
    expect(findItems(graph(), 'table 2')).toEqual(['F2']);
    expect(findItems(graph(), '  ')).toEqual([]);
  });
});

describe('layout', () => {
  it('draws the columns left to right and never overlaps two items', () => {
    const points = layoutGraph(graph());
    expect(points.get('R1')!.x).toBeLessThan(points.get('C1')!.x);
    expect(points.get('C2')!.x).toBeLessThan(points.get('C1')!.x);
    expect(points.get('C1')!.x).toBeLessThan(points.get('F1')!.x);
    expect(points.get('F1')!.x).toBeLessThan(points.get('D1')!.x);
    const facts = ['F1', 'F2', 'F3'].map((id) => points.get(id)!.y).sort((a, b) => a - b);
    expect(facts[1] - facts[0]).toBeGreaterThanOrEqual(NODE_HEIGHT);
    expect(facts[2] - facts[1]).toBeGreaterThanOrEqual(NODE_HEIGHT);
  });

  it('orders a column by what its items link to, so links cross less', () => {
    const crossed = {
      claims: [
        { id: 'C1', rests_on: ['F2'] },
        { id: 'C2', rests_on: ['F1'] },
      ],
      facts: [{ id: 'F1' }, { id: 'F2' }],
    };
    const [claims, facts] = orderColumns(mapGraph(JSON.stringify(crossed))!).filter((c) => c.length);
    expect(claims.indexOf('C1') < claims.indexOf('C2')).toBe(facts.indexOf('F2') < facts.indexOf('F1'));
  });

  it('spreads wanted tops apart as little as it can', () => {
    const step = spread([0, 1000])[1] - spread([0, 1000])[0];
    expect(step).toBe(1000);
    const [a, b] = spread([50, 50]);
    expect(b - a).toBeGreaterThanOrEqual(NODE_HEIGHT);
    expect((a + b) / 2).toBeCloseTo(50);
  });
});

describe('chainLinks', () => {
  it('keeps the links on a path through the item, not one that skips it', () => {
    const skipping = {
      facts: [{ id: 'F1' }],
      claims: [{ id: 'C1', rests_on: ['F1'] }],
      recommendations: [{ id: 'R1', rests_on: ['C1', 'F1'] }],
    };
    const g = mapGraph(JSON.stringify(skipping))!;
    expect([...chainLinks(g, 'C1')].sort()).toEqual(['C1->F1', 'R1->C1']);
    expect([...chainLinks(g, 'R1')].sort()).toEqual(['C1->F1', 'R1->C1', 'R1->F1']);
  });
});

describe('subgraph', () => {
  it('keeps the chosen items and their links, and closes up the empty columns', () => {
    const g = subgraph(graph(), chainOf(graph(), 'C2'));
    expect(g.nodes.map((n) => [n.id, n.column])).toEqual([
      ['R1', 0],
      ['C1', 2],
      ['C2', 1],
      ['F1', 3],
      ['F2', 3],
      ['D1', 4],
    ]);
    expect(g.links.every((l) => g.nodes.some((n) => n.id === l.source))).toBe(true);
    expect(subgraph(graph(), chainOf(graph(), 'R2')).nodes.map((n) => n.column)).toEqual([0, 1]);
  });
});

describe('frameFor', () => {
  const view = { width: 1000, height: 600 };
  const margins = { top: 0, right: 0, bottom: 0, left: 0 };

  it('centres a small chain at no more than 1.1', () => {
    expect(frameFor([{ x: 0, y: 0 }], view, margins)).toEqual({ x: NODE_WIDTH / 2, y: NODE_HEIGHT / 2, zoom: 1.1 });
  });

  it('shifts the centre away from a margin, so the items sit in the free part', () => {
    const frame = frameFor([{ x: 0, y: 0 }], view, { ...margins, right: 400 })!;
    expect(frame.x).toBeGreaterThan(NODE_WIDTH / 2);
  });

  it('gives up on a chain too big to read whole', () => {
    const tall = Array.from({ length: 40 }, (_, i) => ({ x: 0, y: i * 100 }));
    expect(frameFor(tall, view, margins)).toBeNull();
    expect(READABLE_ZOOM).toBeGreaterThan(600 / (39 * 100 + NODE_HEIGHT));
  });
});

describe('marginsFor', () => {
  it('keeps room for the card on the right of a wide canvas', () => {
    expect(marginsFor({ width: 1200, height: 600 }, true)).toMatchObject({ right: 360, bottom: 100 });
    expect(marginsFor({ width: 1200, height: 600 }, false)).toMatchObject({ right: 24 });
  });

  it('keeps the bottom half for the card on a narrow canvas, and more room for a wrapped toolbar', () => {
    const narrow = marginsFor({ width: 400, height: 600 }, true);
    expect(narrow).toMatchObject({ right: 24, bottom: 300 });
    expect(narrow.top).toBeGreaterThan(marginsFor({ width: 1200, height: 600 }, true).top);
  });
});

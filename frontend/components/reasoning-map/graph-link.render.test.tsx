import { act } from 'react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { renderInto } from '@/lib/test-render';
import { GraphLinkProvider, type GraphLink, type GraphView } from './graph-link';
import { MapView } from './map-view';
import { ReferencesProvider } from './reference-pill';
import { planCatalog } from './references';
import { MapMarkdown } from './map-markdown';

// The graph itself needs a browser's layout; these tests are about getting to it.
vi.mock('./map-graph-view', () => ({
  MapGraphView: ({ view, onView }: { view: GraphView; onView: (view: GraphView) => void }) => (
    <div>
      <p data-testid="chain">{view.isolated ?? 'whole map'}</p>
      <button type="button" onClick={() => onView({ isolated: null, selected: null })}>
        Whole map
      </button>
    </div>
  ),
}));

// jsdom lays nothing out, so it has no scrolling.
beforeAll(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

const MAP = '- **C1 (Results).** Offices stay empty. Rests on F1.\n- **F1 (Results).** Vacancy rose to 20 percent.';
const PLAN = '- **A1 (on C1’s premise that offices stay empty).** Check the vacancy series.';
const refs = { items: { ...planCatalog(PLAN), ...planCatalog(MAP) }, briefSources: {}, addendumSources: {} };

const button = (text: string) => [...document.body.querySelectorAll('button')].find((b) => b.textContent === text);
const click = (el: Element | undefined) =>
  act(async () => el?.dispatchEvent(new MouseEvent('click', { bubbles: true })));
const tab = (name: string) => [...document.body.querySelectorAll('[role="tab"]')].find((t) => t.textContent === name);

async function pillCard(id: string, link: GraphLink) {
  const page = await renderInto(
    <ReferencesProvider value={refs}>
      <GraphLinkProvider value={link}>
        <MapMarkdown markdown={`See ${id}.`} />
      </GraphLinkProvider>
    </ReferencesProvider>,
  );
  await click(button(id));
  return page;
}

describe("a pill's card", () => {
  it('opens a map item in the graph', async () => {
    const open = vi.fn();
    const page = await pillCard('C1', { open, focus: null });
    await click(button('Show this chain in the graph'));
    expect(open).toHaveBeenCalledWith('C1');
    await page.unmount();
  });

  it("offers no graph for an argument check, which the graph doesn't draw", async () => {
    const page = await pillCard('A1', { open: vi.fn(), focus: null });
    expect(button('A1')).toBeDefined();
    expect(button('Show this chain in the graph')).toBeUndefined();
    await page.unmount();
  });

  it('offers no graph before the run has one', async () => {
    const page = await pillCard('C1', { open: null, focus: null });
    expect(button('Show this chain in the graph')).toBeUndefined();
    await page.unmount();
  });
});

describe('the map step', () => {
  const mapView = (link: GraphLink) => (
    <GraphLinkProvider value={link}>
      <MapView markdown={MAP} json="{}" />
    </GraphLinkProvider>
  );
  const selected = () => document.body.querySelector('[role="tab"][aria-selected="true"]')?.textContent;

  it('defaults to Map on the project page', async () => {
    const page = await renderInto(<MapView projectLayout markdown={MAP} json="{}" />);
    expect(selected()).toBe('Map');
    await page.unmount();
  });

  it('opens on the map, and on the graph when a pill asked for an item', async () => {
    const plain = await renderInto(mapView({ open: null, focus: null }));
    expect(selected()).toBe('Map');
    await plain.unmount();
    const asked = await renderInto(mapView({ open: null, focus: { id: 'C1', seq: 1 } }));
    expect(selected()).toBe('Graph');
    await asked.unmount();
  });

  it("keeps the reader's own view when they leave the Graph tab and come back", async () => {
    const chain = () => document.body.querySelector('[data-testid="chain"]')?.textContent;
    const choose = (name: string) =>
      act(async () => {
        tab(name)?.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, button: 0 }));
      });
    const page = await renderInto(mapView({ open: null, focus: { id: 'C1', seq: 1 } }));
    expect(chain()).toBe('C1');
    await click(button('Whole map'));
    await choose('Map');
    await choose('Graph');
    expect(chain()).toBe('whole map');
    await page.unmount();
  });

  it('opens the graph again for a new request after the reader went back to the map', async () => {
    const page = await renderInto(mapView({ open: null, focus: { id: 'C1', seq: 1 } }));
    await act(async () => {
      tab('Map')?.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, button: 0 }));
    });
    expect(selected()).toBe('Map');
    await page.rerender(mapView({ open: null, focus: { id: 'C1', seq: 1 } }));
    expect(selected()).toBe('Map');
    await page.rerender(mapView({ open: null, focus: { id: 'F1', seq: 2 } }));
    expect(selected()).toBe('Graph');
    await page.unmount();
  });
});

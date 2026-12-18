import { Virtualizer } from '@tanstack/react-virtual';
import { describe, expect, it } from 'vitest';
import { adjustScrollOnFirstMeasure } from './issue-list-scroll';

const ROW_ESTIMATE = 56;

/** A virtualizer over 200 estimated rows, scrolled to 5000 px, with no element to scroll. */
function scrolledList(): Virtualizer<HTMLElement, Element> {
  const virtualizer = new Virtualizer<HTMLElement, Element>({
    count: 200,
    getScrollElement: () => null,
    estimateSize: () => ROW_ESTIMATE,
    scrollToFn: () => {},
    observeElementRect: () => {},
    observeElementOffset: () => {},
    initialRect: { width: 400, height: 800 },
    initialOffset: 5000,
  });
  virtualizer.shouldAdjustScrollPositionOnItemSizeChange = adjustScrollOnFirstMeasure;
  virtualizer.getVirtualItems(); // reads the initial offset
  return virtualizer;
}

/** How far the list's scroll position moves when row `index` takes `size`. */
function scrollShift(virtualizer: Virtualizer<HTMLElement, Element>, index: number, size: number): number {
  const before = virtualizer.scrollOffset ?? 0;
  virtualizer.resizeItem(index, size);
  return (virtualizer.scrollOffset ?? 0) - before;
}

describe('adjustScrollOnFirstMeasure', () => {
  it('follows a row first measured above the viewport, so the visible rows stay where they are', () => {
    const virtualizer = scrolledList();
    // Row 10 starts at 560 px, far above the 5000 px offset, and measures 90 px instead of 56.
    expect(scrollShift(virtualizer, 10, 90)).toBe(90 - ROW_ESTIMATE);
  });

  it('leaves the scroll alone when a row already measured above the viewport expands or collapses', () => {
    const virtualizer = scrolledList();
    scrollShift(virtualizer, 10, 90);
    expect(scrollShift(virtualizer, 10, 400)).toBe(0);
    expect(scrollShift(virtualizer, 10, 90)).toBe(0);
  });

  it('leaves the scroll alone when a row first measured inside or below the viewport takes its size', () => {
    const virtualizer = scrolledList();
    // Row 95 starts at 5320 px, inside the viewport.
    expect(scrollShift(virtualizer, 95, 90)).toBe(0);
  });
});

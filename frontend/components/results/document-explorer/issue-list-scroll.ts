import type { VirtualItem, Virtualizer } from '@tanstack/react-virtual';

/**
 * Whether a row's size change should move the list's scroll position, for the virtualizer's
 * `shouldAdjustScrollPositionOnItemSizeChange`.
 *
 * A row measured for the first time above the viewport replaces its estimate, and the rows below it
 * move by the difference: the scroll follows, as TanStack does by default, or the visible rows jump
 * while the user scrolls up past rows never drawn before. A row already measured changes size only
 * when it expands or collapses, and then the scroll stays put.
 */
export function adjustScrollOnFirstMeasure<S extends Element | Window, I extends Element>(
  item: VirtualItem,
  _delta: number,
  instance: Virtualizer<S, I>,
): boolean {
  const firstMeasure = !instance.itemSizeCache.has(item.key);
  return firstMeasure && item.start < (instance.scrollOffset ?? 0);
}

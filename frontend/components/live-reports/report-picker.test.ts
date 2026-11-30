import { describe, expect, it } from 'vitest';
import { nextOffset, PAGE_SIZE } from './report-picker';

const page = (n: number) => Array.from({ length: n }, (_, i) => i);

describe('nextOffset', () => {
  it('asks for the page after the ones loaded while pages come back full', () => {
    expect(nextOffset(page(PAGE_SIZE), [page(PAGE_SIZE)])).toBe(PAGE_SIZE);
    expect(nextOffset(page(PAGE_SIZE), [page(PAGE_SIZE), page(PAGE_SIZE)])).toBe(2 * PAGE_SIZE);
  });

  it('stops after a short page', () => {
    expect(nextOffset(page(PAGE_SIZE - 1), [page(PAGE_SIZE), page(PAGE_SIZE - 1)])).toBeUndefined();
    expect(nextOffset([], [[]])).toBeUndefined();
  });
});

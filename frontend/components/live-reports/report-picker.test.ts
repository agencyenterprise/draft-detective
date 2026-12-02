import { describe, expect, it } from 'vitest';
import { nextCursor, PAGE_SIZE, type ReportCursor } from './report-picker';

const page = (n: number): ReportCursor[] =>
  Array.from({ length: n }, (_, i) => ({
    id: `r${i}`,
    last_updated_at: `2026-11-30T10:00:0${i % 10}.123456+00:00` as unknown as Date,
  }));

describe('nextCursor', () => {
  it('starts the next page after the last report of a full one, timestamp untouched', () => {
    const full = page(PAGE_SIZE);
    expect(nextCursor(full)).toEqual({ id: full.at(-1)!.id, last_updated_at: full.at(-1)!.last_updated_at });
  });

  it('stops after a short page', () => {
    expect(nextCursor(page(PAGE_SIZE - 1))).toBeUndefined();
    expect(nextCursor([])).toBeUndefined();
  });
});

import { describe, expect, it } from 'vitest';

import { mapItemTexts } from './reasoning-map';

describe('mapItemTexts', () => {
  it('keeps only the item text, however the quoted sentence ends', () => {
    // The map is rendered by code now: a sentence ending in "?" or "!" gets no extra period.
    const map = [
      '- **C1 (Conclusions; line 15).** Is housing affordable? Rests on F1. Because: x (inferred). Supports R1.',
      '- **R1 (Recommendations; lines 19–20).** States must act now! Rests on C1. Because: y (inferred).',
      '- **F1 (Findings).** Rents rose. Derived: tabulation over D1. Supports C1.',
    ].join('\n');

    expect(mapItemTexts(map)).toEqual({
      C1: 'Is housing affordable?',
      R1: 'States must act now!',
      F1: 'Rents rose.',
    });
  });
});

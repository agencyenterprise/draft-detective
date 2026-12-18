import { describe, expect, it } from 'vitest';

import { mapItemTexts } from '@/components/reasoning-map/items';
import { mapJson } from './reasoning-map';
import type { RunFile } from './live-report-state';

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

describe('mapJson', () => {
  const file = (content: string): RunFile => ({ name: 'reasoning-map.json', content });

  it('indents the map for reading', () => {
    expect(mapJson([file('{"report":"/attachments/r.md","facts":[]}')])).toBe(
      '{\n  "report": "/attachments/r.md",\n  "facts": []\n}',
    );
  });

  it('shows JSON that does not parse as written, and nothing for a run without one', () => {
    expect(mapJson([file('{"report": ')])).toBe('{"report": ');
    expect(mapJson([{ name: 'reasoning-map.md', content: '# Reasoning map' }])).toBeNull();
    expect(mapJson([file('  ')])).toBeNull();
  });
});

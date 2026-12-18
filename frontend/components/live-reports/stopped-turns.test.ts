import { beforeEach, describe, expect, it } from 'vitest';

import { forgetStop, rememberStop, stoppedOn } from './stopped-turns';

describe('stopped turns', () => {
  beforeEach(() => localStorage.clear());

  it('remembers a Stop for its report and mapping pass, across page loads', () => {
    rememberStop('t1', '2026-12-16T17:38:42Z');

    expect(stoppedOn('t1', '2026-12-16T17:38:42Z')).toBe(true);
    // A new pass (the intake rewritten) or another report isn't stopped.
    expect(stoppedOn('t1', '2026-12-16T18:00:00Z')).toBe(false);
    expect(stoppedOn('t2', '2026-12-16T17:38:42Z')).toBe(false);
  });

  it('forgets the Stop once the person sends a message', () => {
    rememberStop('t1', 'pass');
    forgetStop('t1');

    expect(stoppedOn('t1', 'pass')).toBe(false);
  });
});

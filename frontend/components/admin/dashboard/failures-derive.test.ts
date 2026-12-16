import { describe, expect, it } from 'vitest';
import { DashboardFailuresResponse, DashboardFailureCause } from '@/lib/generated-api';
import {
  causesForWorkflow,
  failedAt,
  failureRate,
  reasonLabel,
  sizeBucketsFor,
  summarizeWorkflows,
  workflowsWithFailures,
} from './failures-derive';

function cause(signature: string, workflowCounts: Record<string, number>): DashboardFailureCause {
  return {
    key: `unhandled_exception|${signature}`,
    reason: 'unhandled_exception',
    signature,
    example_message: signature,
    count: Object.values(workflowCounts).reduce((sum, count) => sum + count, 0),
    last_seen_at: new Date('2026-12-14T10:00:00Z'),
    workflow_counts: workflowCounts,
  };
}

describe('causesForWorkflow', () => {
  it("counts only that workflow's runs, most frequent first", () => {
    const causes = [
      cause('Pool exhausted', { figures: 1, abbreviations: 9 }),
      cause('Gateway returned <n>', { figures: 4 }),
      cause('Disk full', { abbreviations: 2 }),
    ];

    const result = causesForWorkflow(causes, 'figures');

    expect(result.map((item) => [item.cause.signature, item.count])).toEqual([
      ['Gateway returned <n>', 4],
      ['Pool exhausted', 1],
    ]);
  });

  it('keeps every cause at its full count without a workflow', () => {
    const causes = [cause('Pool exhausted', { figures: 1, abbreviations: 9 }), cause('Disk full', { figures: 12 })];

    const result = causesForWorkflow(causes, null);

    expect(result.map((item) => [item.cause.signature, item.count])).toEqual([
      ['Disk full', 12],
      ['Pool exhausted', 10],
    ]);
  });
});

describe('workflowsWithFailures', () => {
  it('adds up each workflow across causes, the most failed first', () => {
    const causes = [cause('Pool exhausted', { figures: 1, abbreviations: 9 }), cause('Disk full', { figures: 12 })];

    expect(workflowsWithFailures(causes)).toEqual([
      { workflowType: 'figures', failed: 13 },
      { workflowType: 'abbreviations', failed: 9 },
    ]);
  });
});

describe('sizeBucketsFor', () => {
  const overall = [{ label: 'Under 20 pages', min_pages: 0, max_pages: 20, runs: 10, failed: 3 }];
  const data = {
    size_buckets: overall,
    size_buckets_by_workflow: { figures: [{ ...overall[0], runs: 4, failed: 1 }] },
  } as unknown as DashboardFailuresResponse;

  it('uses every run without a workflow', () => {
    expect(sizeBucketsFor(data, null)).toBe(overall);
  });

  it("uses the workflow's own runs", () => {
    expect(sizeBucketsFor(data, 'figures')[0]).toMatchObject({ runs: 4, failed: 1 });
  });

  it('shows empty buckets for a workflow that did not run', () => {
    expect(sizeBucketsFor(data, 'abbreviations')).toEqual([{ ...overall[0], runs: 0, failed: 0 }]);
  });
});

describe('failureRate', () => {
  it('has no rate for a size nothing ran on', () => {
    expect(failureRate({ label: 'x', min_pages: 200, max_pages: null, runs: 0, failed: 0 })).toBeNull();
  });

  it('divides failed runs by runs', () => {
    expect(failureRate({ label: 'x', min_pages: 0, max_pages: 20, runs: 8, failed: 2 })).toBe(0.25);
  });
});

describe('reasonLabel', () => {
  it('names a run failed before reasons were recorded', () => {
    expect(reasonLabel(null)).toBe('Unknown');
  });
});

describe('summarizeWorkflows', () => {
  it('names the most hit workflows and counts the rest', () => {
    const summary = summarizeWorkflows({ a: 1, b: 5, c: 3 }, { a: 'Alpha', b: 'Beta', c: 'Gamma' });

    expect(summary).toBe('Beta, Gamma +1');
  });

  it('falls back to the slug for a workflow without a name', () => {
    expect(summarizeWorkflows({ retired_check: 2 }, {})).toBe('retired_check');
  });
});

describe('failedAt', () => {
  const created = new Date('2026-12-01T10:00:00Z');

  it('is when the run failed, not when it was created', () => {
    const failed = new Date('2026-12-01T12:00:00Z');

    expect(failedAt({ created_at: created, failed_at: failed })).toBe(failed);
  });

  it('falls back to the creation time for a run without an end time', () => {
    expect(failedAt({ created_at: created, failed_at: null })).toBe(created);
  });
});

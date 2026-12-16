import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DashboardFailureCause, WorkflowUsageItem } from '@/lib/generated-api';
import { renderInto, Rendered } from '@/lib/test-render';
import { AssessmentsTable } from './assessments-table';

function workflow(type: string, failed: number): WorkflowUsageItem {
  return {
    type,
    name: `${type} name`,
    is_internal: false,
    is_retired: false,
    runs: 10,
    statuses: { completed: 10 - failed, failed, cancelled: 0, running: 0, pending: 0, awaiting_approval: 0 },
    median_duration_seconds: 12,
    thumbs_up: 0,
    thumbs_down: 0,
  };
}

const GATEWAY: DashboardFailureCause = {
  key: 'unhandled_exception|Gateway returned <n>',
  reason: 'unhandled_exception',
  signature: 'Gateway returned <n>',
  example_message: 'Gateway returned 502',
  count: 3,
  last_seen_at: new Date('2026-12-14T10:00:00Z'),
  workflow_counts: { figures: 3 },
};

let rendered: Rendered | null = null;

afterEach(async () => {
  await rendered?.unmount();
  rendered = null;
});

async function click(element: Element | null | undefined) {
  if (!element) throw new Error('nothing to click');
  await act(async () => (element as HTMLElement).click());
}

function button(label: string): HTMLButtonElement | undefined {
  return [...(rendered?.container.querySelectorAll('button') ?? [])].find(
    (candidate) => candidate.textContent?.trim() === label,
  );
}

describe('AssessmentsTable', () => {
  it("sends a cause's runs to the Failures tab with its assessment", async () => {
    const onShowRuns = vi.fn();
    rendered = await renderInto(
      <AssessmentsTable workflows={[workflow('figures', 3)]} causes={[GATEWAY]} onShowRuns={onShowRuns} />,
    );

    await click(rendered.container.querySelector('button[aria-label="Causes of figures name failures"]'));
    await click(button('Show runs'));

    expect(onShowRuns).toHaveBeenCalledWith('figures', GATEWAY.key);
  });

  it('sends every failed run of the assessment, whatever the cause', async () => {
    const onShowRuns = vi.fn();
    rendered = await renderInto(
      <AssessmentsTable workflows={[workflow('figures', 3)]} causes={[GATEWAY]} onShowRuns={onShowRuns} />,
    );

    await click(rendered.container.querySelector('button[aria-label="Causes of figures name failures"]'));
    await click(button('Show every failed run of this assessment'));

    expect(onShowRuns).toHaveBeenCalledWith('figures', null);
  });

  it('opens only rows with failures, once the causes have loaded', async () => {
    rendered = await renderInto(
      <AssessmentsTable
        workflows={[workflow('figures', 3), workflow('abbreviations', 0)]}
        causes={undefined}
        onShowRuns={vi.fn()}
      />,
    );
    const expandable = () => rendered!.container.querySelectorAll('button[aria-expanded]').length;

    expect(expandable()).toBe(0);

    await rendered.rerender(
      <AssessmentsTable
        workflows={[workflow('figures', 3), workflow('abbreviations', 0)]}
        causes={[GATEWAY]}
        onShowRuns={vi.fn()}
      />,
    );

    expect(expandable()).toBe(1);
  });
});

'use client';

import { useGroupBySeverity } from '@/context/group-by-severity-context';
import { Issue } from '@/lib/generated-api';
import { useVirtualizer } from '@tanstack/react-virtual';
import { Ref, useImperativeHandle, useMemo } from 'react';
import { issueListRows } from './issue-list-rows';
import { adjustScrollOnFirstMeasure } from './issue-list-scroll';
import { GroupHeader, IssueRow } from './issue-row';

export interface IssuesListHandle {
  scrollToIssue: (issue: Issue) => void;
}

interface IssuesListProps {
  ref?: Ref<IssuesListHandle>;
  issues: Issue[];
  scrollElement: HTMLElement | null;
  activeIssueId: string | null;
  readOnly: boolean;
  onSelect: (issue: Issue) => void;
}

/**
 * The issue queue: grouped by severity unless the project turns that off, one flat row per issue, expanding in
 * place into the same body the margin note shows. Virtualised, because turning
 * passing checks on can push this past six hundred rows.
 */
export function IssuesList({ ref, issues, scrollElement, activeIssueId, readOnly, onSelect }: IssuesListProps) {
  const groupBySeverity = useGroupBySeverity();
  const rows = useMemo(() => issueListRows(issues, groupBySeverity), [issues, groupBySeverity]);

  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollElement,
    estimateSize: (index) => (rows[index].kind === 'header' ? 33 : 56),
    overscan: 8,
    getItemKey: (index) => {
      const row = rows[index];
      return row.kind === 'header' ? `header-${row.severity}` : row.issue.id;
    },
  });

  // Expanding a row in place should not yank the scroll position around it, but a row measured for the first time
  // above the viewport must still move it, or the visible rows jump while the user scrolls up.
  virtualizer.shouldAdjustScrollPositionOnItemSizeChange = adjustScrollOnFirstMeasure;

  useImperativeHandle(
    ref,
    () => ({
      scrollToIssue: (issue: Issue) => {
        const index = rows.findIndex((row) => row.kind === 'issue' && row.issue.id === issue.id);
        if (index >= 0) virtualizer.scrollToIndex(index, { align: 'start' });
      },
    }),
    [rows, virtualizer],
  );

  return (
    <div style={{ height: virtualizer.getTotalSize(), position: 'relative', width: '100%' }}>
      {virtualizer.getVirtualItems().map((virtualItem) => {
        const row = rows[virtualItem.index];
        return (
          <div
            key={virtualItem.key}
            data-index={virtualItem.index}
            ref={virtualizer.measureElement}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              width: '100%',
              transform: `translateY(${virtualItem.start}px)`,
            }}
          >
            {row.kind === 'header' ? (
              <GroupHeader severity={row.severity} count={row.count} />
            ) : (
              <IssueRow
                issue={row.issue}
                active={activeIssueId === row.issue.id}
                readOnly={readOnly}
                onSelect={onSelect}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}

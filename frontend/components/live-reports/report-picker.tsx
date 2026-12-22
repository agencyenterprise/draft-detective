'use client';

import { Button } from '@/components/ui/button';
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { listLiveReportsEndpointApiLiveReportsGet, type LiveReportSummary } from '@/lib/generated-api';
import { useInfiniteQuery } from '@tanstack/react-query';
import { formatDistanceToNow } from 'date-fns';
import { Check, ChevronsUpDown, Loader2 } from 'lucide-react';
import { useState } from 'react';
import { useDebounce } from 'use-debounce';

/** Every page of the picker's list; invalidate it when a report is created. */
export const REPORT_LIST_KEY = ['live-reports', 'list'] as const;

export const PAGE_SIZE = 20;

/** Where the next page starts: after the last report listed. */
export type ReportCursor = Pick<LiveReportSummary, 'id' | 'last_updated_at'>;

/**
 * The next page starts after the last report of this one, or there is none when
 * this one came back short. Paging after a report, not by position, keeps a
 * report that gets a new turn meanwhile from shifting the pages.
 */
export function nextCursor(lastPage: ReportCursor[]): ReportCursor | undefined {
  const last = lastPage.at(-1);
  return lastPage.length < PAGE_SIZE || !last ? undefined : { id: last.id, last_updated_at: last.last_updated_at };
}

interface ReportPickerProps {
  currentId: string | null;
  /** The open report's title, which may not be on a loaded page. */
  currentTitle: string | null;
  onOpen: (id: string) => void;
}

/**
 * Opens one of the person's live reports, which are projects. The server searches
 * the titles and returns them a page at a time, most recent activity first, so the
 * list scales to any number of reports.
 */
export function ReportPicker({ currentId, currentTitle, onOpen }: ReportPickerProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [debouncedSearch] = useDebounce(search.trim(), 300);

  const list = useInfiniteQuery({
    queryKey: [...REPORT_LIST_KEY, debouncedSearch],
    queryFn: ({ pageParam }) =>
      listLiveReportsEndpointApiLiveReportsGet({
        query: {
          search: debouncedSearch || undefined,
          limit: PAGE_SIZE,
          // Sent back exactly as the server gave it: the timestamp arrives as a string,
          // and a Date would round its microseconds off.
          after_updated_at: pageParam?.last_updated_at,
          after_id: pageParam?.id,
        },
      }),
    initialPageParam: undefined as ReportCursor | undefined,
    getNextPageParam: nextCursor,
    enabled: open,
  });
  const reports = list.data?.pages.flat() ?? [];
  const searching = list.isFetching && !list.isFetchingNextPage;

  const choose = (id: string) => {
    setOpen(false);
    setSearch('');
    onOpen(id);
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" role="combobox" aria-expanded={open} className="w-80 justify-between font-normal">
          <span className="truncate">{currentId ? (currentTitle ?? 'Untitled report') : 'Open a live report'}</span>
          <ChevronsUpDown className="ml-2 size-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-96 p-0" align="end">
        {/* The server filters; the list shows what it returns, in its order. */}
        <Command shouldFilter={false}>
          <CommandInput placeholder="Search live reports by title…" value={search} onValueChange={setSearch} />
          <CommandList className="max-h-96">
            <CommandEmpty>
              {list.isPending || searching
                ? 'Searching…'
                : list.isError
                  ? "Couldn't load your live reports."
                  : 'No live report matches.'}
            </CommandEmpty>
            <CommandGroup>
              {reports.map((report) => (
                <CommandItem key={report.id} value={report.id} onSelect={() => choose(report.id)}>
                  <Check className={`size-4 shrink-0 ${report.id === currentId ? 'opacity-100' : 'opacity-0'}`} />
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate">{report.title ?? 'Untitled report'}</span>
                    <span className="text-muted-foreground text-xs">
                      Updated {formatDistanceToNow(new Date(report.last_updated_at), { addSuffix: true })}
                    </span>
                  </div>
                  {report.is_running && <Loader2 className="text-muted-foreground size-4 shrink-0 animate-spin" />}
                </CommandItem>
              ))}
              {list.hasNextPage && (
                <CommandItem
                  value="__more__"
                  onSelect={() => void list.fetchNextPage()}
                  disabled={list.isFetchingNextPage}
                  className="text-muted-foreground justify-center"
                >
                  {list.isFetchingNextPage ? <Loader2 className="size-4 animate-spin" /> : 'Show more reports'}
                </CommandItem>
              )}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

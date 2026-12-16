'use client';

import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { createContext, useContext, useMemo, type ReactNode } from 'react';
import { linkParts, type PlanItem, type References } from './references';

/** What the run's ids and citations stand for: the plan's items, and each document's sources. */
export interface ReportReferences {
  items: Record<string, PlanItem>;
  /** The brief's list, which the brief and the change plan cite as [S3]. */
  briefSources: Record<string, string>;
  /** The addendum's own list, cited as [3]. */
  addendumSources: Record<string, string>;
}

const ReferencesContext = createContext<ReportReferences | null>(null);

export function ReferencesProvider({ value, children }: { value: ReportReferences; children: ReactNode }) {
  return <ReferencesContext.Provider value={value}>{children}</ReferencesContext.Provider>;
}

/** The references a document's text can point to; none outside a live report. */
export function useDocumentReferences(cites: 'brief' | 'addendum'): References | null {
  const refs = useContext(ReferencesContext);
  // Kept while the run's files don't change, so the pills (and a card left open)
  // survive the page's polling while the agent works.
  return useMemo(
    () => refs && { items: refs.items, sources: cites === 'addendum' ? refs.addendumSources : refs.briefSources },
    [refs, cites],
  );
}

/**
 * An id or a citation in the text, as a pill. Clicking it opens what it stands
 * for: the item's text, where in the report it comes from and its reason, or the
 * source's full reference. Verdicts stay in the brief and the notes; the card is
 * only for reference.
 */
export function ReferencePill({ label, kind, refs }: { label: string; kind: 'item' | 'source'; refs: References }) {
  const item = kind === 'item' ? refs.items[label] : undefined;
  const source = kind === 'source' ? refs.sources[label] : undefined;
  if (!item && !source) return <>{label}</>;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="bg-primary/10 text-primary hover:bg-primary/20 cursor-pointer focus-visible:ring-ring mx-px rounded px-1 font-mono text-[0.85em] font-medium focus-visible:ring-2 focus-visible:outline-none"
        >
          {label}
        </button>
      </PopoverTrigger>
      <PopoverContent className="flex w-96 max-w-[calc(100vw-2rem)] flex-col gap-1.5 text-sm" align="start">
        {item ? <ItemCard item={item} /> : <SourceCard label={label} citation={source!} />}
      </PopoverContent>
    </Popover>
  );
}

function ItemCard({ item }: { item: PlanItem }) {
  return (
    <>
      <p className="text-muted-foreground text-xs font-semibold tracking-wide uppercase">
        {item.id} · {item.kind}
      </p>
      <p>{item.text}</p>
      {item.section && <p className="text-muted-foreground text-xs">In the report: {item.section}</p>}
      {item.premise && (
        <p className="text-muted-foreground">
          Tests {item.target}&apos;s premise that {item.premise}
        </p>
      )}
      {item.because && (
        <p className="text-muted-foreground">
          Because: {item.because}
          {item.basis && <span className="italic"> ({item.basis})</span>}
        </p>
      )}
      {item.from && <p className="text-muted-foreground">{item.from}</p>}
    </>
  );
}

function SourceCard({ label, citation }: { label: string; citation: string }) {
  return (
    <>
      <p className="text-muted-foreground text-xs font-semibold tracking-wide uppercase">Source {label}</p>
      <p className="break-words">
        {linkParts(citation).map((part, i) =>
          part.href ? (
            <a
              key={i}
              href={part.href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 hover:underline"
            >
              {part.text}
            </a>
          ) : (
            part.text
          ),
        )}
      </p>
    </>
  );
}

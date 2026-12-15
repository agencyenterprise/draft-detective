'use client';

import { ChevronDown, ChevronRight } from 'lucide-react';

/**
 * The keyboard way into an expandable table row. The row itself also toggles
 * on click, so this stops its own click from reaching the row and toggling twice.
 */
export function ExpandButton({ isOpen, label, onToggle }: { isOpen: boolean; label: string; onToggle: () => void }) {
  return (
    <button
      type="button"
      aria-expanded={isOpen}
      aria-label={label}
      className="rounded-sm p-0.5 text-muted-foreground hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
      onClick={(event) => {
        event.stopPropagation();
        onToggle();
      }}
    >
      {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
    </button>
  );
}

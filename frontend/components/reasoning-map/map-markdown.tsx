'use client';

import { Markdown, markdownComponents } from '@/components/shared/markdown';
import { useMemo } from 'react';
import { ReferencePill, useDocumentReferences } from './reference-pill';
import { PILL, rehypeReferences } from './references';
import { plainIds } from './items';

interface MapMarkdownProps {
  markdown: string;
  cites?: 'brief' | 'addendum';
  urlTransform?: (url: string) => string;
}

export function MapMarkdown({ markdown, cites = 'brief', urlTransform }: MapMarkdownProps) {
  const refs = useDocumentReferences(cites);
  // A new component type on every render would remount each pill and close its
  // card; this one changes only when the run's references do.
  const referenceProps = useMemo(
    () =>
      refs && {
        rehypePlugins: [rehypeReferences(refs)],
        components: {
          ...markdownComponents,
          [PILL]: (props: Record<string, unknown>) => (
            <ReferencePill
              label={String(props['data-ref'])}
              kind={props['data-kind'] as 'item' | 'source'}
              refs={refs}
            />
          ),
        },
      },
    [refs],
  );
  return (
    <div className="max-w-none text-sm leading-relaxed">
      {/* No images: a web page a researcher read could plant one whose URL carries
          data out, and the browser would fetch it as soon as the note shows. */}
      <Markdown urlTransform={urlTransform} disallowedElements={['img']} {...referenceProps}>
        {plainIds(markdown)}
      </Markdown>
    </div>
  );
}

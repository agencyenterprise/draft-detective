import JSZip from 'jszip';
import { describe, expect, it, vi } from 'vitest';
import { downloadFile } from '@/lib/file-download';
import { downloadMarkdownAsDocx, markdownToDocx } from './markdown-docx';

vi.mock('@/lib/file-download', () => ({ downloadFile: vi.fn() }));

/** The `<w:p>` elements of the generated document, as XML strings. */
async function paragraphsOf(markdown: string): Promise<string[]> {
  const zip = await JSZip.loadAsync(await (await markdownToDocx(markdown)).arrayBuffer());
  const xml = (await zip.file('word/document.xml')?.async('string')) ?? '';
  return xml.match(/<w:p>[\s\S]*?<\/w:p>/g) ?? [];
}

/** Each run of a paragraph as its text, prefixed with "⏎" when it opens with a line break. */
function runsOf(paragraph: string): string[] {
  return (paragraph.match(/<w:r>[\s\S]*?<\/w:r>/g) ?? []).map((run) => {
    const text = run.match(/<w:t[^>]*>([\s\S]*?)<\/w:t>/)?.[1] ?? '';
    return `${run.includes('<w:br/>') ? '⏎' : ''}${text}`;
  });
}

async function quoteRuns(markdown: string): Promise<string[][]> {
  const paragraphs = await paragraphsOf(markdown);
  return paragraphs.filter((p) => p.includes('w:left="720"')).map(runsOf);
}

// Word ignores "\n" inside a run, so the patched library splits blockquote
// lines into runs separated by <w:br/> (patches/@mohtasham__md-to-docx@*.patch).
describe('markdownToDocx blockquotes', () => {
  it('keeps soft line breaks as Word line breaks', async () => {
    expect(await quoteRuns('> line one\n> line two\n> line three')).toEqual([['line one', '⏎line two', '⏎line three']]);
  });

  it('keeps hard line breaks as Word line breaks', async () => {
    const runs = await quoteRuns('> line one  \n> line two\\\n> line three');
    expect(runs).toHaveLength(1);
    expect(runs[0].join('')).toBe('line one⏎line two⏎line three');
  });

  it('keeps separate quote paragraphs separate', async () => {
    expect(await quoteRuns('> first\n> more\n>\n> second')).toEqual([['first', '⏎more'], ['second']]);
  });

  it.each([
    ['an external link', 'https://example.com'],
    ['an internal link', '#target'],
    ['an unsafe link, rendered as text', 'javascript:alert(1)'],
  ])('keeps line breaks inside %s', async (_, href) => {
    const runs = await quoteRuns(`# Target\n\n> before [first\n> second](${href}) after`);
    expect(runs).toEqual([['before ', 'first', '⏎second', ' after']]);
  });

  it('leaves line breaks outside blockquotes alone', async () => {
    const paragraphs = await paragraphsOf('plain one\nplain two');
    expect(paragraphs.some((p) => p.includes('<w:br/>'))).toBe(false);
  });
});

describe('downloadMarkdownAsDocx', () => {
  it('saves the converted document under the given name with a .docx extension', async () => {
    await downloadMarkdownAsDocx('# Report', 'reviewer-2');

    expect(vi.mocked(downloadFile)).toHaveBeenCalledOnce();
    const [{ filename, blob }] = vi.mocked(downloadFile).mock.calls[0];
    expect(filename).toBe('reviewer-2.docx');
    const zip = await JSZip.loadAsync(await blob.arrayBuffer());
    expect(await zip.file('word/document.xml')?.async('string')).toContain('Report');
  });
});

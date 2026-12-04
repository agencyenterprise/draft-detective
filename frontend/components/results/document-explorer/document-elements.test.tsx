import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import ReactMarkdown from 'react-markdown';
import { REHYPE_PLUGINS, REMARK_PLUGINS } from './document-view';

/** A document's text through the plugins the document explorer renders it with. */
function render(markdown: string): HTMLElement {
  const html = renderToStaticMarkup(
    <ReactMarkdown remarkPlugins={REMARK_PLUGINS} rehypePlugins={REHYPE_PLUGINS}>
      {markdown}
    </ReactMarkdown>,
  );
  const container = document.createElement('div');
  container.innerHTML = html;
  return container;
}

describe('the elements a document may render', () => {
  it.each([
    ['base', '<base href="https://attacker.example/">'],
    ['meta', '<meta http-equiv="refresh" content="0;url=https://attacker.example/">'],
    ['link', '<link rel="stylesheet" href="https://attacker.example/x.css">'],
    ['object', '<object data="https://attacker.example/x"></object>'],
    ['embed', '<embed src="https://attacker.example/x">'],
    ['form', '<form action="https://attacker.example/"><button>Sign in</button></form>'],
    ['svg', '<svg><use href="https://attacker.example/x.svg#a"></use></svg>'],
    ['template', '<template><img src="x"></template>'],
  ])('leaves out a planted <%s>', (tag, html) => {
    const page = render(`Before.\n\n${html}\n\nAfter.`);

    expect(page.querySelector(tag)).toBeNull();
    expect(page.textContent).toContain('After.');
  });

  it('keeps the text of an element it leaves out', () => {
    const page = render('<form><button>Sign in</button></form>');

    expect(page.querySelector('form, button')).toBeNull();
    expect(page.textContent).toContain('Sign in');
  });

  it('keeps what a document is made of: markdown, tables, raw inline HTML, task lists and math', () => {
    const page = render(
      [
        '# Title',
        '',
        'Text with **bold**, a footnote[^1], H<sub>2</sub>O and x<sup>2</sup>.',
        '',
        '| A | B |',
        '| - | - |',
        '| 1 | 2 |',
        '',
        '- [x] done',
        '',
        '$$\\frac{a}{\\sqrt{b}} + \\sum_{i=1}^{n} x_i^2$$',
        '',
        '[^1]: The note.',
      ].join('\n'),
    );

    for (const tag of ['h1', 'strong', 'sub', 'sup', 'table', 'td', 'li', 'math', 'mfrac', 'msqrt', 'msubsup']) {
      expect(page.querySelector(tag), tag).not.toBeNull();
    }
    expect(page.querySelector('input[type="checkbox"]')).not.toBeNull();
    expect(page.querySelector('section[data-footnotes]')).not.toBeNull();
  });
});

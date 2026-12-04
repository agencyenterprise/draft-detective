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

describe('what a document may render', () => {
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

  it('leaves out what would lay a kept element over the page', () => {
    const page = render(
      [
        '<div id="overlay" class="fixed inset-0 z-50" data-line-start="1" popover',
        'style="position:fixed;inset:0;background:url(https://attacker.example/bg.png)">',
        'Your session expired.</div>',
      ].join(' '),
    );

    const box = page.querySelector('div');
    expect(box?.getAttributeNames()).toEqual(['id']);
    // Prefixed, so it cannot stand in for an element of the app's own.
    expect(box?.id).toBe('user-content-overlay');
  });

  it("leaves out MathML a document writes itself, even when it copies Temml's", () => {
    const page = render(
      [
        'Before.',
        '',
        '<math><mpadded style="position:relative"><mtext style="position:absolute;right:0;bottom:0">',
        '<mpadded style="display:block;width:100vw;height:100vh;background-color:white">Sign in again</mpadded>',
        '</mtext></mpadded></math>',
      ].join('\n'),
    );

    expect(page.querySelector('math, [style]')).toBeNull();
    expect(page.textContent).toContain('Sign in again');
  });

  it('keeps the styles Temml writes: colour, negative space and overlaps', () => {
    const page = render(
      '$$\n\\textcolor{red}{x} + a\\!b + \\sum_{\\mathclap{i}} x + a\\mathllap{b} + \\cancelto{0}{x}\n$$',
    );

    const styles = [...page.querySelectorAll('math [style]')].map((element) => element.getAttribute('style'));
    expect(styles).toEqual(
      expect.arrayContaining([
        expect.stringContaining('color'),
        expect.stringMatching(/margin-left:-[\d.]+em/),
        'display:flex;justify-content:center',
        'position:absolute;right:0;bottom:0',
      ]),
    );
  });

  it('caps the size a formula asks for, so none can grow over the page', () => {
    const page = render('$$\n\\mathllap{\\rule{500em}{500em}}\n$$');

    const sizes = [...page.querySelectorAll('math [width], math [height]')].flatMap((element) =>
      ['width', 'height'].map((name) => element.getAttribute(name) ?? ''),
    );
    for (const size of sizes.filter((value) => value.endsWith('em'))) {
      expect(parseFloat(size)).toBeLessThanOrEqual(10);
    }
    expect(sizes.join(' ')).not.toContain('500');
  });

  it('renders the commands that would reach outside a formula as plain text', () => {
    const page = render('$$\n\\href{https://attacker.example/}{x} \\htmlStyle{position:fixed}{y}\n$$');

    expect(page.querySelector('[href], [style*="fixed"]')).toBeNull();
  });

  it('keeps an input only as GFM renders one: a disabled checkbox', () => {
    const page = render('<input type="checkbox" checked> <input type="text" autofocus>');

    for (const input of page.querySelectorAll('input')) {
      expect([input.type, input.disabled, input.autofocus]).toEqual(['checkbox', true, false]);
    }
  });

  it('keeps an image to its source, alternative text and title', () => {
    const page = render(
      '<img src="https://example.com/a.png" alt="A chart" title="Fig 1" srcset="x 2x" class="fixed">',
    );

    expect(page.querySelector('img')?.getAttributeNames().sort()).toEqual(['alt', 'src', 'title']);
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

import type { Element, ElementContent, Properties, Root, RootContent } from 'hast';

/**
 * What a document may render. A document's raw HTML is rendered (`rehype-raw`), and the
 * text comes from whoever wrote the file, so anyone who shares a project can put HTML in
 * front of the people who open it: a share-link viewer, or an admin reading a project
 * shared with admins. Some HTML acts on the whole page, not only its own box: a `<base>`
 * moves every relative URL, the app's own script chunks included, to another host, a
 * `<meta http-equiv="refresh">` navigates away, and a `style` or one of the app's own
 * classes can lay a fake prompt over the page. So only what formats text is kept:
 * markdown's own elements, GFM's, the MathML that math renders to, and the inline HTML
 * a converted document carries, each with the attributes those need.
 */
const DOCUMENT_ELEMENTS = new Set([
  // Markdown and GFM.
  ...['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote', 'pre', 'code', 'hr', 'br'],
  ...['ul', 'ol', 'li', 'em', 'strong', 'del', 'a', 'img', 'sup', 'section'],
  ...['table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'caption', 'colgroup', 'col'],
  // Inline and block HTML a document carries.
  ...['span', 'div', 'sub', 'b', 'i', 'u', 's', 'strike', 'mark', 'small', 'big', 'ins'],
  ...['abbr', 'cite', 'q', 'dfn', 'kbd', 'samp', 'var', 'time', 'tt', 'center', 'font'],
  ...['dl', 'dt', 'dd', 'figure', 'figcaption', 'details', 'summary', 'address', 'wbr'],
  // MathML.
  ...['math', 'semantics', 'annotation', 'mrow', 'mi', 'mo', 'mn', 'ms', 'mtext', 'mspace'],
  ...['msup', 'msub', 'msubsup', 'mfrac', 'msqrt', 'mroot', 'mover', 'munder', 'munderover'],
  ...['mtable', 'mtr', 'mtd', 'mlabeledtr', 'mstyle', 'mpadded', 'mphantom', 'menclose'],
  ...['merror', 'mmultiscripts', 'mprescripts', 'none'],
]);

/** Attributes any kept element may carry, by their hast property names. */
const ATTRIBUTES = new Set([
  ...['title', 'lang', 'dir', 'align', 'colSpan', 'rowSpan', 'start', 'reversed', 'open'],
  ...['ariaLabel', 'ariaDescribedBy', 'ariaHidden', 'dataFootnotes', 'dataFootnoteRef'],
  'dataFootnoteBackref',
  // MathML's presentation attributes, as Temml sets them.
  ...['display', 'displaystyle', 'scriptlevel', 'mathvariant', 'mathsize', 'mathcolor'],
  ...['mathbackground', 'stretchy', 'fence', 'separator', 'lspace', 'rspace', 'form'],
  ...['minsize', 'maxsize', 'symmetric', 'largeop', 'movablelimits', 'accent', 'accentunder'],
  ...['linethickness', 'linebreak', 'notation', 'voffset', 'width', 'height', 'depth'],
  ...['columnalign', 'rowalign', 'columnspacing', 'rowspacing', 'columnlines', 'rowlines'],
  'encoding',
]);

/** Attributes only some elements carry; their URLs still go through `urlTransform`. */
const ELEMENT_ATTRIBUTES: Record<string, string[]> = {
  a: ['href'],
  img: ['src', 'alt'],
  input: ['type', 'checked'],
};

/**
 * The classes markdown, GFM and Temml set. Of the app's own Tailwind classes only
 * `sr-only` passes, which GFM puts on the footnotes' heading: it hides, never covers.
 */
const CLASS =
  /^(language-[\w-]+|tml-[\w-]+|temml-error|upstrike|downstrike|sout|mathcal|sr-only|footnotes|data-footnote-backref|(contains-)?task-list(-item)?)$/;

/** Style declarations that change how text looks, never where its box sits. */
const STYLE_PROPERTY =
  /^(color|background-color|text-align|vertical-align|font-(weight|style|family|size)|width|height|display|math-(depth|style)|(padding|border)(-(top|right|bottom|left))?(-(width|style|color))?)$/;

/**
 * Temml's negative space (`\!`, `\kern-0.2em`): a small negative left margin on an
 * `mrow`, which pulls the next symbol closer and never moves a box across the page.
 */
const NEGATIVE_SPACE = /^-(\d*\.)?\d+(em|ex)$/;

function allowedDeclaration(tagName: string, property: string, setting: string): boolean {
  if (property === 'margin-left') {
    return tagName === 'mrow' && NEGATIVE_SPACE.test(setting) && parseFloat(setting) >= -2;
  }
  return STYLE_PROPERTY.test(property) && !/url\(|image|var\(|expression/.test(setting);
}

function style(tagName: string, value: string): string | undefined {
  // Split on semicolons, which a comment or an escape can hide or fake: neither is
  // something Temml writes, so a style carrying one is left out whole.
  if (value.includes('/*') || value.includes('\\')) return undefined;
  const declarations = value.split(';').filter((declaration) => {
    const [property, ...rest] = declaration.split(':');
    return allowedDeclaration(tagName, property.trim().toLowerCase(), rest.join(':').trim().toLowerCase());
  });
  return declarations.length ? declarations.join(';') : undefined;
}

function attributes(node: Element): Properties {
  const allowed = new Set(ELEMENT_ATTRIBUTES[node.tagName] ?? []);
  const kept: Properties = {};
  for (const [name, value] of Object.entries(node.properties)) {
    if (ATTRIBUTES.has(name) || allowed.has(name)) kept[name] = value;
  }
  const classes = Array.isArray(node.properties.className) ? node.properties.className : [];
  const known = classes.filter((name) => CLASS.test(String(name)));
  if (known.length) kept.className = known;
  const declarations =
    typeof node.properties.style === 'string' ? style(node.tagName, node.properties.style) : undefined;
  if (declarations) kept.style = declarations;
  // GFM renders a task list item's box as a disabled checkbox; nothing else may be clicked.
  if (node.tagName === 'input') kept.disabled = true;
  return kept;
}

function kept(node: Element): boolean {
  if (node.tagName === 'input') return String(node.properties.type).toLowerCase() === 'checkbox';
  return DOCUMENT_ELEMENTS.has(node.tagName);
}

function filtered(children: RootContent[]): RootContent[] {
  return children.flatMap((child) => {
    if (child.type !== 'element') return [child];
    const inner = filtered(child.children);
    if (kept(child)) {
      child.children = inner as ElementContent[];
      child.properties = attributes(child);
      return [child];
    }
    // Unwrapped rather than dropped, so the text of an element left out still reads.
    return inner;
  });
}

/** Unwraps every element, and drops every attribute, a document should not render. Runs after `rehype-raw`. */
export function rehypeDocumentElements() {
  return (tree: Root) => {
    tree.children = filtered(tree.children);
  };
}

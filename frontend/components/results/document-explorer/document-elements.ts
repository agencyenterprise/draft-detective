import type { Element, ElementContent, Root, RootContent } from 'hast';

/**
 * The elements a document may render. A document's raw HTML is rendered (`rehype-raw`),
 * and the text comes from whoever wrote the file, so anyone who shares a project can put
 * HTML in front of the people who open it: a share-link viewer, or an admin reading a
 * project shared with admins. Some elements act on the whole page, not only their own
 * box: a `<base>` moves every relative URL, the app's own script chunks included, to
 * another host, and a `<meta http-equiv="refresh">` navigates away. So only elements
 * that format text are kept: markdown's own, GFM's, the MathML that math renders to,
 * and the inline HTML a converted document carries.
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

function kept(node: Element): boolean {
  // GFM renders a task list item's box as a disabled checkbox.
  if (node.tagName === 'input') return node.properties.type === 'checkbox';
  return DOCUMENT_ELEMENTS.has(node.tagName);
}

function filtered(children: RootContent[]): RootContent[] {
  return children.flatMap((child) => {
    if (child.type !== 'element') return [child];
    const inner = filtered(child.children);
    if (kept(child)) {
      child.children = inner as ElementContent[];
      return [child];
    }
    // Unwrapped rather than dropped, so the text of an element left out still reads.
    return inner;
  });
}

/** Unwraps every element a document should not render. Runs after `rehype-raw`. */
export function rehypeDocumentElements() {
  return (tree: Root) => {
    tree.children = filtered(tree.children);
  };
}

import { defaultSchema, type Options as Schema } from 'rehype-sanitize';

/**
 * What a document may render. A document's raw HTML is rendered (`rehype-raw`), and the
 * text comes from whoever wrote the file, so anyone who shares a project can put HTML in
 * front of the people who open it: a share-link viewer, or an admin reading a project
 * shared with admins. Some HTML acts on the whole page, not only its own box: a `<base>`
 * moves every relative URL, the app's own script chunks included, to another host, a
 * `<meta http-equiv="refresh">` navigates away, and a `style` or one of the app's own
 * classes can lay a fake prompt over the page.
 *
 * So the raw HTML goes through `rehype-sanitize` with GitHub's schema, which keeps
 * markdown's and GFM's own elements and unwraps anything else, before math is rendered.
 * The schema has no `style` and no MathML: a document's own HTML can neither position a
 * box nor pass for a formula. Math is rendered afterwards from the document's LaTeX by
 * Temml (`MATH_OPTIONS`), whose output is the only MathML and the only styles the page
 * gets from a document.
 */
export const DOCUMENT_SCHEMA: Schema = {
  ...defaultSchema,
  tagNames: [
    ...(defaultSchema.tagNames ?? []),
    ...['u', 'mark', 'small', 'abbr', 'cite', 'dfn', 'caption', 'colgroup', 'col'],
    ...['figure', 'figcaption', 'wbr'],
  ],
  attributes: {
    ...defaultSchema.attributes,
    img: [...(defaultSchema.attributes?.img ?? []), 'alt', 'title'],
  },
  protocols: {
    ...defaultSchema.protocols,
    // An extracted image's reference, which `documentUrlTransform` turns into its
    // download path, and the inline images an annotation example carries.
    src: [...(defaultSchema.protocols?.src ?? []), 'draftdetective', 'data'],
  },
  strip: ['script', 'style'],
};

/**
 * Temml's options. It is left untrusted (its default), so `\href`, `\htmlStyle` and the
 * like render as plain text, and every size a formula asks for (`\rule`, `\kern`,
 * `\mathllap{\rule{…}}`) is capped at 10em or 100pt, so no formula can grow over the page.
 */
export const MATH_OPTIONS = { maxSize: [10, 100] };

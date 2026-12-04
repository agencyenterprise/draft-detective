import type { Element, Root, RootContent } from 'hast';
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
 * So the tree goes through `rehype-sanitize` with GitHub's schema, which keeps markdown's
 * and GFM's own elements and unwraps anything else, extended with what this app renders
 * on top: the MathML Temml writes, a few more inline elements a converted document
 * carries, and the image sources `DocumentImage` reads. `style` passes the schema only to
 * be filtered declaration by declaration in `rehypeDocumentStyles`, run right after.
 */

const MATHML = [
  ...['math', 'semantics', 'annotation', 'mrow', 'mi', 'mo', 'mn', 'ms', 'mtext', 'mspace'],
  ...['msup', 'msub', 'msubsup', 'mfrac', 'msqrt', 'mroot', 'mover', 'munder', 'munderover'],
  ...['mtable', 'mtr', 'mtd', 'mlabeledtr', 'mstyle', 'mpadded', 'mphantom', 'menclose'],
  ...['merror', 'mmultiscripts', 'mprescripts', 'none'],
];

type AttributeList = NonNullable<Schema['attributes']>[string];

/** MathML's presentation attributes, as Temml sets them, and its classes. */
const MATHML_ATTRIBUTES: AttributeList = [
  ...['display', 'displaystyle', 'scriptlevel', 'mathvariant', 'mathsize', 'mathcolor'],
  ...['mathbackground', 'stretchy', 'fence', 'separator', 'lspace', 'rspace', 'form'],
  ...['minsize', 'maxsize', 'symmetric', 'largeop', 'movablelimits', 'accent', 'accentunder'],
  ...['linethickness', 'linebreak', 'notation', 'voffset', 'width', 'height', 'depth'],
  ...['columnalign', 'rowalign', 'columnspacing', 'rowspacing', 'columnlines', 'rowlines'],
  'encoding',
  ['className', /^tml-[\w-]+$/, 'upstrike', 'downstrike', 'sout', 'mathcal'],
];

export const DOCUMENT_SCHEMA: Schema = {
  ...defaultSchema,
  tagNames: [
    ...(defaultSchema.tagNames ?? []),
    ...['u', 'mark', 'small', 'abbr', 'cite', 'dfn', 'caption', 'colgroup', 'col'],
    ...['figure', 'figcaption', 'wbr'],
    ...MATHML,
  ],
  attributes: {
    ...defaultSchema.attributes,
    ...Object.fromEntries(MATHML.map((tag) => [tag, MATHML_ATTRIBUTES])),
    img: [...(defaultSchema.attributes?.img ?? []), 'alt', 'title'],
    span: [['className', 'temml-error']],
    '*': [...(defaultSchema.attributes?.['*'] ?? []), 'style'],
  },
  protocols: {
    ...defaultSchema.protocols,
    // An extracted image's reference, which `documentUrlTransform` turns into its
    // download path, and the inline images an annotation example carries.
    src: [...(defaultSchema.protocols?.src ?? []), 'draftdetective', 'data'],
  },
  strip: ['script', 'style'],
};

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

function restyle(node: Element): void {
  if (node.properties.style === undefined) return;
  const kept = typeof node.properties.style === 'string' ? style(node.tagName, node.properties.style) : undefined;
  if (kept) node.properties.style = kept;
  else delete node.properties.style;
}

function filterStyles(children: RootContent[]): void {
  for (const child of children) {
    if (child.type !== 'element') continue;
    restyle(child);
    filterStyles(child.children);
  }
}

/** Keeps only the style declarations that format text. Runs after `rehype-sanitize`. */
export function rehypeDocumentStyles() {
  return (tree: Root) => filterStyles(tree.children);
}

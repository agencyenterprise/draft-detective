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
  // Temml's own classes. None is a Tailwind class, so none can restyle the page.
  [
    'className',
    /^(tml|ff|chr|wbk|longdiv|phasor)-[\w-]+$/,
    ...['menclose', 'circle-pad', 'textcircle', 'wbk-acc', 'upstrike', 'downstrike', 'sout', 'mathcal'],
  ],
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
  /^(color|background-color|text-align|vertical-align|justify-content|font-(weight|style|family|size)|width|height|display|math-(depth|style)|(padding|border)(-(top|right|bottom|left))?(-(width|style|color))?)$/;

const MATHML_TAGS = new Set(MATHML);

/**
 * The positioning Temml writes, each only where it writes it, so it moves a symbol
 * within its formula and never a box across the page:
 * - negative space (`\!`, `\kern-0.2em`): a small negative left margin on an `mrow`;
 * - `\cancelto`'s arrow: a small `left` on an `mrow`;
 * - `\mathllap`: `position:relative` on a MathML element, and, directly inside such an
 *   `mpadded`, exactly `position:absolute;right:0;bottom:0`, pinned to its corner.
 */
const PINNED = 'position:absolute;right:0;bottom:0';
const SMALL_EM = /^-?(\d*\.)?\d+(em|ex)$/;

function smallEm(setting: string, low: number, high: number): boolean {
  return SMALL_EM.test(setting) && parseFloat(setting) >= low && parseFloat(setting) <= high;
}

function allowedDeclaration(tagName: string, property: string, setting: string): boolean {
  if (property === 'margin-left') return tagName === 'mrow' && smallEm(setting, -2, -0.000001);
  if (property === 'left') return tagName === 'mrow' && smallEm(setting, 0, 1);
  if (property === 'position') return MATHML_TAGS.has(tagName) && setting === 'relative';
  return STYLE_PROPERTY.test(property) && !/url\(|image|var\(|expression/.test(setting);
}

function style(tagName: string, value: string, inRelativePad: boolean): string | undefined {
  // Split on semicolons, which a comment or an escape can hide or fake: neither is
  // something Temml writes, so a style carrying one is left out whole.
  if (value.includes('/*') || value.includes('\\')) return undefined;
  if (inRelativePad && MATHML_TAGS.has(tagName) && value.replace(/[\s;]+$|\s/g, '') === PINNED) return PINNED;
  const declarations = value.split(';').filter((declaration) => {
    const [property, ...rest] = declaration.split(':');
    const setting = rest.join(':').trim().toLowerCase();
    return allowedDeclaration(tagName, property.trim().toLowerCase(), setting);
  });
  return declarations.length ? declarations.join(';') : undefined;
}

function restyle(node: Element, inRelativePad: boolean): void {
  if (node.properties.style === undefined) return;
  const value = node.properties.style;
  const kept = typeof value === 'string' ? style(node.tagName, value, inRelativePad) : undefined;
  if (kept) node.properties.style = kept;
  else delete node.properties.style;
}

function filterStyles(children: RootContent[], inRelativePad = false): void {
  for (const child of children) {
    if (child.type !== 'element') continue;
    restyle(child, inRelativePad);
    const relativePad = child.tagName === 'mpadded' && child.properties.style === 'position:relative';
    filterStyles(child.children, relativePad);
  }
}

/** Keeps only the style declarations that format text. Runs after `rehype-sanitize`. */
export function rehypeDocumentStyles() {
  return (tree: Root) => filterStyles(tree.children);
}

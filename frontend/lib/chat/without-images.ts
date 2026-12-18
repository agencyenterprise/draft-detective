/** A markdown image, `![alt](url)`, which a browser would fetch as soon as it shows. */
const IMAGE = /!\[([^\]]*)\]\(([^)\s]*)[^)]*\)/g;

/**
 * The messages with every markdown image turned into a plain link, in any text
 * they carry (replies, reasoning, tool results). The guided view shows no images
 * either: a web page a researcher read could plant one whose URL carries data out.
 */
export function withoutImages<T>(messages: T[]): T[] {
  const clean = (value: unknown): unknown => {
    if (typeof value === 'string') return value.replace(IMAGE, '[$1]($2)');
    if (Array.isArray(value)) return value.map(clean);
    if (value && typeof value === 'object') {
      return Object.fromEntries(Object.entries(value).map(([key, inner]) => [key, clean(inner)]));
    }
    return value;
  };
  return messages.map((message) => clean(message) as T);
}

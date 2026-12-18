import { MAP_JSON } from '@/components/reasoning-map/items';
import type { RunFile } from './live-report-state';

/**
 * The map's JSON as it stands, indented for reading, or null before the mapper
 * writes it. JSON that doesn't parse is shown as written, so a map the mapper is
 * still fixing can be read too.
 */
export function mapJson(files: RunFile[]): string | null {
  const raw = files.find((f) => f.name === MAP_JSON)?.content;
  if (!raw?.trim()) return null;
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
}

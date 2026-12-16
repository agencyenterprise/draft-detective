export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail?: string,
  ) {
    super(detail ?? `HTTP ${status}`);
    this.name = 'ApiError';
  }
}

/**
 * FastAPI's reason in an error body: its `detail`, when that is a string. A request-validation 422's
 * `detail` is a list of objects, and a proxy's error page is not JSON: neither is a reason to show.
 */
export function detailOf(body: unknown): string | undefined {
  const detail: unknown = (body as { detail?: unknown } | null | undefined)?.detail;
  return typeof detail === 'string' ? detail : undefined;
}

/** The ApiError for a failed response read without the generated client, such as a streamed request. */
export async function apiErrorFrom(response: Response): Promise<ApiError> {
  const text = await response.text().catch(() => '');
  let body: unknown;
  try {
    body = JSON.parse(text);
  } catch {
    body = undefined;
  }
  return new ApiError(response.status, detailOf(body));
}

export function isApiError(error: unknown, status?: number): error is ApiError {
  return error instanceof ApiError && (status === undefined || error.status === status);
}

/**
 * What to tell the user about a failed request or action:
 * - an ApiError: the server's own reason (its `detail`), or `fallback` when there is none, since a bare
 *   "HTTP <status>" means nothing to the user;
 * - a TypeError: `fallback`. `fetch` throws one when the backend is unreachable ("Failed to fetch"), and
 *   a TypeError from a bug is no more use to the user;
 * - any other Error: its own message, which our code wrote for the user ("Not signed in", a chat
 *   stream's error text);
 * - anything else: `fallback`.
 */
export function getErrorMessage(error: unknown, fallback: string): string {
  if (isApiError(error)) return error.detail || fallback;
  if (error instanceof Error && !(error instanceof TypeError)) return error.message;
  return fallback;
}

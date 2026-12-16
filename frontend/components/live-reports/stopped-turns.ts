/**
 * A person's Stop on a report's mapping pass, kept in the browser: the page carries an
 * unfinished map's checks on by itself (`finishesMapAlone`), and a reload or a second
 * tab must not undo the Stop. Another browser doesn't see it. Storage may be missing or
 * refuse: then only the open page remembers.
 */

const key = (threadId: string) => `live-report:stopped:${threadId}`;

/** Remember that the person stopped the turn of this mapping pass (``pass``: when its intake was written). */
export function rememberStop(threadId: string, pass: string): void {
  try {
    localStorage.setItem(key(threadId), pass);
  } catch {
    // Storage unavailable: the page's own memory still holds the Stop.
  }
}

/** A new message goes on: the Stop no longer holds. */
export function forgetStop(threadId: string): void {
  try {
    localStorage.removeItem(key(threadId));
  } catch {
    // Nothing kept, nothing to forget.
  }
}

/** Whether the person stopped this mapping pass, in this browser. */
export function stoppedOn(threadId: string, pass: string): boolean {
  try {
    return localStorage.getItem(key(threadId)) === pass;
  } catch {
    return false;
  }
}

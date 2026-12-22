import type { WordChatThreadSummary } from '@/lib/generated-api';

/**
 * How the pane lists its conversations about a document: by their first message, and
 * when each was last carried on.
 */

/** A conversation's name in the list: its first message, or its date for one without. */
export function conversationTitle(thread: WordChatThreadSummary): string {
  // Conversations started before titles were kept have none until their next message.
  return thread.title || `Conversation of ${new Date(thread.created_at).toLocaleDateString()}`;
}

/** When it was last carried on: the time today, the day this year, the date otherwise. */
export function lastActive(thread: WordChatThreadSummary, now: Date = new Date()): string {
  // Generated `Date` fields arrive as ISO strings.
  const at = new Date(thread.last_turn_at);
  if (at.toDateString() === now.toDateString()) {
    return at.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  }
  if (at.getFullYear() === now.getFullYear()) {
    return at.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  }
  return at.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

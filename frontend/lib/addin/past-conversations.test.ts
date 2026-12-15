import { describe, expect, it } from 'vitest';
import type { WordChatThreadSummary } from '@/lib/generated-api';
import { conversationTitle, lastActive } from './past-conversations';

const NOW = new Date(2026, 11, 15, 16, 30);

function thread(lastTurnAt: Date, title: string | null = 'Are the abbreviations defined?'): WordChatThreadSummary {
  // As the SDK hands them over: dates as ISO strings, whatever the types say.
  const iso = lastTurnAt.toISOString() as unknown as Date;
  return { id: 't1', title, created_at: iso, last_turn_at: iso, current: false };
}

describe('conversationTitle', () => {
  it('names a conversation by its first message', () => {
    expect(conversationTitle(thread(NOW))).toBe('Are the abbreviations defined?');
  });

  it('names one started before titles were kept by its date', () => {
    expect(conversationTitle(thread(new Date(2026, 10, 2), null))).toBe(
      `Conversation of ${new Date(2026, 10, 2).toLocaleDateString()}`,
    );
  });
});

describe('lastActive', () => {
  const hasYear = (text: string) => text.includes('2025') || text.includes('2026');

  it('gives the time for today, the day for this year and the full date otherwise', () => {
    const today = lastActive(thread(new Date(2026, 11, 15, 9, 5)), NOW);
    const thisYear = lastActive(thread(new Date(2026, 2, 3)), NOW);
    const lastYear = lastActive(thread(new Date(2025, 2, 3)), NOW);

    expect(today).toMatch(/\d:\d\d/);
    expect(hasYear(thisYear) || /\d:\d\d/.test(thisYear)).toBe(false);
    expect(hasYear(lastYear)).toBe(true);
  });
});

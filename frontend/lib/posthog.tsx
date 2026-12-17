'use client';

import posthog from 'posthog-js';
import { PostHogProvider as PHProvider } from 'posthog-js/react';

const posthogKey = process.env.NEXT_PUBLIC_POSTHOG_KEY;

/** PostHog runs only with a key; without one, callers must not call it (posthog-js warns on every call before init). */
export const posthogEnabled = Boolean(posthogKey);

if (typeof window !== 'undefined' && posthogKey) {
  posthog.init(posthogKey, {
    api_host: process.env.NEXT_PUBLIC_POSTHOG_HOST || 'https://us.i.posthog.com',
    person_profiles: 'identified_only',
    autocapture: true,
    defaults: '2025-11-30',
  });
}

export function PostHogProvider({ children }: { children: React.ReactNode }) {
  if (!posthogEnabled) {
    return <>{children}</>;
  }
  return <PHProvider client={posthog}>{children}</PHProvider>;
}

export { posthog };

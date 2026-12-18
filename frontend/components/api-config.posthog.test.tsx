import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ComponentType } from 'react';
import { renderInto, type Rendered } from '@/lib/test-render';

const posthogMock = vi.hoisted(() => ({ init: vi.fn(), identify: vi.fn(), reset: vi.fn() }));
vi.mock('posthog-js', () => ({ default: posthogMock }));

const session = vi.hoisted(() => ({ status: 'authenticated' as 'authenticated' | 'unauthenticated' }));
vi.mock('next-auth/react', () => ({
  useSession: () => ({
    status: session.status,
    data:
      session.status === 'authenticated'
        ? { accessToken: 'token', expires: '2999-01-01T00:00:00.000Z', user: { email: 'a@b.test', name: 'A' } }
        : null,
    update: async () => null,
  }),
}));

/** Loads ApiConfig afresh, so `lib/posthog` reads the key as this test set it. */
async function loadApiConfig(key: string): Promise<ComponentType> {
  vi.stubEnv('NEXT_PUBLIC_POSTHOG_KEY', key);
  vi.resetModules();
  return (await import('@/components/api-config')).ApiConfig;
}

describe('ApiConfig and PostHog', () => {
  let rendered: Rendered | undefined;

  beforeEach(() => vi.clearAllMocks());

  afterEach(async () => {
    await rendered?.unmount();
    rendered = undefined;
    vi.unstubAllEnvs();
  });

  it.each(['authenticated', 'unauthenticated'] as const)(
    'leaves PostHog alone when it has no key (%s)',
    async (status) => {
      session.status = status;
      const ApiConfig = await loadApiConfig('');

      rendered = await renderInto(<ApiConfig />);

      expect(posthogMock.init).not.toHaveBeenCalled();
      expect(posthogMock.identify).not.toHaveBeenCalled();
      expect(posthogMock.reset).not.toHaveBeenCalled();
    },
  );

  it('identifies a signed-in user when PostHog has a key', async () => {
    session.status = 'authenticated';
    const ApiConfig = await loadApiConfig('phc_test');

    rendered = await renderInto(<ApiConfig />);

    expect(posthogMock.init).toHaveBeenCalledOnce();
    expect(posthogMock.identify).toHaveBeenCalledWith('a@b.test', { email: 'a@b.test', name: 'A' });
  });

  it('resets PostHog on sign-out when it has a key', async () => {
    session.status = 'unauthenticated';
    const ApiConfig = await loadApiConfig('phc_test');

    rendered = await renderInto(<ApiConfig />);

    expect(posthogMock.reset).toHaveBeenCalledOnce();
  });
});

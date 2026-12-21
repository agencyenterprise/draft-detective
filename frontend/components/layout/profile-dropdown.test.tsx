import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { flush, renderInto } from '@/lib/test-render';
import { ProfileDropdown } from './profile-dropdown';

const account = vi.hoisted(() => ({ role: 'USER' }));
vi.mock('@/lib/hooks/use-user-me', () => ({ useUserMe: () => ({ data: account }) }));
vi.mock('@/context/experimental-features-context', () => ({
  useExperimentalFeatures: () => ({ showExperimentalFeatures: false, isUpdating: false }),
}));

afterEach(() => vi.unstubAllGlobals());

describe('Live Reports navigation', () => {
  it.each(['USER', 'RAND', 'ADMIN'])('offers the route only to admins, with Alpha features off (%s)', async (role) => {
    account.role = role;
    vi.stubGlobal(
      'ResizeObserver',
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    const page = await renderInto(<ProfileDropdown user={{ name: 'Reader' }} />);
    await act(() => page.container.querySelector('button')?.click());
    await flush();
    expect(document.querySelector('a[href="/account"]')).not.toBeNull();
    expect(Boolean(document.querySelector('a[href="/live-reports"]'))).toBe(role === 'ADMIN');
    await page.unmount();
  });
});

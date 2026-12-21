'use client';

import { useExperimentalFeatures } from '@/context/experimental-features-context';
import { UserRole } from '@/lib/generated-api';
import { useUserMe } from '@/lib/hooks/use-user-me';
import { Menu, MenuButton, MenuItem, MenuItems, MenuSection, MenuSeparator } from '@headlessui/react';
import { ChevronDown } from 'lucide-react';
import Image from 'next/image';
import Link from 'next/link';
import { Badge } from '../ui/badge';
import { Switch } from '../ui/switch';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '../ui/tooltip';

const userNavigation = [
  { name: 'Settings', href: '/account' },
  { name: 'MCP Server', href: '/connect' },
  { name: 'Help improve accuracy', href: '/annotate' },
];
// A plain <a>, not <Link>: it's an Auth.js route handler, not a page. An explicit destination:
// without one, Auth.js returns to whatever the last sign-in asked for, which after a Word add-in
// sign-in on this domain is the add-in's page.
const SIGN_OUT_HREF = '/api/auth/signout?callbackUrl=%2F';
const MENU_LINK_CLASS =
  'block px-4 py-2 text-sm text-popover-foreground data-focus:bg-accent data-focus:outline-hidden';
const adminNavigation = [
  { name: 'Usage Dashboard', href: '/dashboard' },
  { name: 'Manage Users', href: '/users' },
  { name: 'User Feedback', href: '/feedbacks' },
  { name: 'Annotation Results', href: '/annotation-results' },
  { name: 'Logs', href: '/logs' },
  { name: 'Live Reports', href: '/live-reports', experimental: true },
];

interface User {
  name?: string | null;
  email?: string | null;
  image?: string | null;
}

interface ProfileDropdownProps {
  user: User;
}

/** Avatar diameter in px. */
const AVATAR_SIZE = 26;

/** Initials from a name or email, for accounts with no picture. */
function initialsOf(name?: string | null, email?: string | null): string {
  const source = name?.trim() || email?.split('@')[0] || '';
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  if (parts.length === 0) return '?';
  return (parts[0][0] + (parts[1]?.[0] ?? '')).toUpperCase();
}

export function ProfileDropdown({ user }: ProfileDropdownProps) {
  const { showExperimentalFeatures, setShowExperimentalFeatures, isUpdating } = useExperimentalFeatures();
  const { data: userMe } = useUserMe();

  return (
    <Menu as="div" className="relative ml-3">
      <MenuButton className="relative flex max-w-xs items-center gap-1 rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
        <span className="absolute -inset-1.5" />
        <span className="sr-only">Open user menu</span>
        {user.image ? (
          <Image
            alt={user.name ?? 'User'}
            src={user.image}
            className="rounded-full outline -outline-offset-1 outline-black/5"
            width={AVATAR_SIZE}
            height={AVATAR_SIZE}
            style={{ width: AVATAR_SIZE, height: AVATAR_SIZE }}
          />
        ) : (
          <span
            aria-hidden
            className="flex items-center justify-center rounded-full bg-primary font-semibold text-primary-foreground"
            style={{ width: AVATAR_SIZE, height: AVATAR_SIZE, fontSize: Math.round(AVATAR_SIZE * 0.4) }}
          >
            {initialsOf(user.name, user.email)}
          </span>
        )}
        <ChevronDown className="size-3.5 text-muted-foreground" />
      </MenuButton>

      <MenuItems
        transition
        className="absolute right-0 z-10 mt-2 max-h-[calc(100dvh-4rem)] w-56 origin-top-right overflow-y-auto rounded-md bg-popover py-1 shadow-lg outline outline-border transition data-closed:scale-95 data-closed:transform data-closed:opacity-0 data-enter:duration-200 data-enter:ease-out data-leave:duration-75 data-leave:ease-in"
      >
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <MenuItem>
                <label className="flex items-center justify-between px-4 py-2 text-sm text-popover-foreground cursor-pointer data-focus:bg-accent data-focus:outline-hidden">
                  <span>Alpha features</span>
                  <Switch
                    checked={showExperimentalFeatures}
                    onCheckedChange={setShowExperimentalFeatures}
                    disabled={isUpdating}
                  />
                </label>
              </MenuItem>
            </TooltipTrigger>
            <TooltipContent side="left" className="max-w-xs">
              Enable early access to new features that are still in development. These may be unstable or change without
              notice.
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <MenuSeparator className="my-1 h-px bg-border" />
        {userNavigation.map((item) => (
          <MenuItem key={item.name}>
            <Link href={item.href} className={MENU_LINK_CLASS}>
              {item.name}
            </Link>
          </MenuItem>
        ))}
        <MenuItem>
          {/* The rule reads app/api/auth/[...nextauth]/route.ts as a page; it's a route handler. */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a href={SIGN_OUT_HREF} className={MENU_LINK_CLASS}>
            Sign out
          </a>
        </MenuItem>
        {userMe?.role === UserRole.Admin && (
          <>
            <MenuSeparator className="my-1 h-px bg-border" />

            <MenuSection>
              <div className="px-4 py-2 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                Admin only
              </div>
              {adminNavigation.map((item) => (
                <MenuItem key={item.name}>
                  <Link href={item.href} className={MENU_LINK_CLASS}>
                    <span className="flex items-center justify-between gap-2">
                      {item.name}
                      {item.experimental && (
                        <Badge variant="secondary" className="px-1.5 text-[10px]">
                          Experimental
                        </Badge>
                      )}
                    </span>
                  </Link>
                </MenuItem>
              ))}
            </MenuSection>
          </>
        )}
      </MenuItems>
    </Menu>
  );
}

import { UserRole } from '@/lib/generated-api';
import { useUserMe } from '@/lib/hooks/use-user-me';

/**
 * Who may open a project's Reasoning Map tab: administrators, and users who
 * turned on Alpha features. Every way in (the tab, its route, links to it)
 * asks here, so they cannot disagree.
 */
export function useMapAccess() {
  const { data: user, isPending, error } = useUserMe();
  const isAdmin = user?.role === UserRole.Admin;
  return {
    canOpenMap: isAdmin || (user?.show_experimental_features ?? false),
    /** The API serves the agents' conversation to administrators only. */
    canReadConversation: isAdmin,
    isPending,
    error,
  };
}

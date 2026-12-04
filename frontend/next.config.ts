import type { NextConfig } from 'next';

const apiUrl = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

const nextConfig: NextConfig = {
  output: 'standalone',
  // Keep `next dev` from writing managed blocks into frontend/AGENTS.md: agentRules for the
  // agent rules, experimental.agentUpgrade (Next 16.5+) for the upgrade-reminder block. The
  // repo's agent instructions live in the root AGENTS.md.
  agentRules: false,
  experimental: { agentUpgrade: false },
  // MCP clients are often configured with `<origin>/mcp` (no trailing slash). When the
  // frontend and API share an origin, the reverse proxy can send that path here, where the
  // auth proxy (proxy.ts) would answer with the sign-in page (issue #774). A 307 keeps the
  // method and body, and redirects run before proxy.ts.
  redirects: async () => [{ source: '/mcp', destination: `${apiUrl}/mcp/`, permanent: false }],
  // No `webpack` hook: Next 16 runs Turbopack by default and exits when it finds one with
  // no `turbopack` config. File polling for mounts that don't report changes is
  // `pnpm dev:poll` (WATCHPACK_POLLING).
  images: {
    remotePatterns: [
      { protocol: 'https', hostname: 'ui-avatars.com' },
      { protocol: 'https', hostname: 'lh3.googleusercontent.com' },
    ],
  },
};

export default nextConfig;

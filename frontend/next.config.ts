import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Stops `next dev` from writing AGENTS.md and CLAUDE.md into this folder.
  agentRules: false,
  experimental: { agentUpgrade: false },
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        // In a frame of another site, a person could be tricked into clicking "Post".
        { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
      ],
    },
  ],
};

export default nextConfig;

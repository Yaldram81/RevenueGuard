import type { NextConfig } from "next";

const BACKEND_ORIGIN = process.env.RG_BACKEND_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next",
  experimental: {
    cpus: 1,
  },
  async rewrites() {
    return [
      {
        source: "/api/v3/:path*",
        destination: `${BACKEND_ORIGIN}/api/v3/:path*`,
      },
    ];
  },
};

export default nextConfig;

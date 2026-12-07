import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["172.20.241.184", "127.0.0.1"],
  experimental: {
    turbopackPluginRuntimeStrategy: "forceWorkerThreads",
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    // On Vercel, vercel.json routes /api/* directly to api/index.py
    if (process.env.VERCEL) {
      return [];
    }
    const backendUrl = (process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:18000").replace(/\/$/, "");
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
      {
        source: "/metrics",
        destination: `${backendUrl}/metrics`,
      },
      {
        source: "/docs",
        destination: `${backendUrl}/docs`,
      },
      {
        source: "/openapi.json",
        destination: `${backendUrl}/openapi.json`,
      },
      {
        source: "/redoc",
        destination: `${backendUrl}/redoc`,
      },
    ];
  },
};

export default nextConfig;

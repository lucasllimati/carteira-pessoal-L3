import type { NextConfig } from "next";

// A API roda em outro processo; o Next repassa só as rotas usadas pela web
// (allowlist), sem expor /docs, /openapi.json nem rotas futuras pela origem web.
const API_URL = process.env.API_URL ?? "http://localhost:8000";
const isDev = process.env.NODE_ENV !== "production";

// O modo dev do Next precisa de eval/inline para o hot reload.
const scriptSrc = isDev ? "'self' 'unsafe-inline' 'unsafe-eval'" : "'self' 'unsafe-inline'";
const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  `script-src ${scriptSrc}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self'",
  "connect-src 'self'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
  // PWA sem service worker: o manifest só da própria origem e nenhum worker.
  "manifest-src 'self'",
  "worker-src 'none'",
].join("; ");

const SECURITY_HEADERS = [
  { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
];

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      { source: "/api/health", destination: `${API_URL}/health` },
      ...[
        "portfolio",
        "portfolios",
        "auth",
        "imports",
        "account",
        "trades",
        "income",
        "assets",
        "allocation",
        "watchlist",
        "market",
        "tax",
        "holdings",
        "reserve",
        "goals",
        "objectives",
        "net-worth",
        "contribution-plan",
        "corporate-events",
        "finance",
        "shares",
        "shared",
        "family",
      ].map((resource) => ({
        source: `/api/${resource}/:path*`,
        destination: `${API_URL}/${resource}/:path*`,
      })),
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: SECURITY_HEADERS }];
  },
};

export default nextConfig;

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
  // Manifest e service worker só da própria origem; o worker só mostra avisos (ADR 0038).
  "manifest-src 'self'",
  "worker-src 'self'",
].join("; ");

const SECURITY_HEADERS = [
  { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  // Página pessoal: fora dos buscadores, mesmo com o endereço público aberto.
  { key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" },
  { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
];

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  experimental: {
    // O proxy das rewrites (/api/*) espera a API por até 90 s, não os 30 s padrão: um envio
    // de até 100 notas em PDF leva até 80 s (BATCH_SECONDS); o Cloudflare Tunnel corta em 100 s.
    proxyTimeout: 90_000,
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
        "notices",
        "market",
        "tax",
        "holdings",
        "pension",
        "reserve",
        "goals",
        "objectives",
        "simulator-scenarios",
        "admin",
        "net-worth",
        "phone-notices",
        "purchase-reasons",
        "contribution-plan",
        "dollar-account",
        "corporate-events",
        "finance",
        "shares",
        "shared",
        "family",
        "fgts",
        "trash",
      ].map((resource) => ({
        source: `/api/${resource}/:path*`,
        destination: `${API_URL}/${resource}/:path*`,
      })),
    ];
  },
  async headers() {
    return [
      { source: "/:path*", headers: SECURITY_HEADERS },
      // Sempre conferido: uma correção no worker não pode esperar o cache do navegador.
      { source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache" }] },
    ];
  },
};

export default nextConfig;

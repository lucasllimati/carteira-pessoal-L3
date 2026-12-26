# apps/web: frontend (@carteira/web)

Interface web responsiva e instalável (PWA; o service worker mostra avisos e recebe o arquivo compartilhado, sem guardar nada no aparelho; ver `src/app/manifest.ts`), em Next.js 16 (App Router) + React 19 + TypeScript + Tailwind 4. Setup geral no [README raiz](../../README.md).

> Next.js 16 tem APIs diferentes das versões antigas: antes de usar uma API nova, consulte `node_modules/next/dist/docs/` (ver `AGENTS.md`).

| Item | Para que serve |
| --- | --- |
| `public` | Arquivos estáticos servidos na raiz: os ícones do app instalado ([README](public/README.md)). |
| `src` | Código da aplicação: rotas em `src/app`, componentes em `src/components`, utilitários e cliente da API em `src/lib` (ver [src/README.md](src/README.md)). |
| `package.json` | Dependências e scripts: `dev` e `start` (escutam só em 127.0.0.1, fora da rede local), `build`, `lint` (eslint), `typecheck` (`next typegen` + `tsc`, porque o Next 16 gera tipos globais de rota como `LayoutProps`), `format` / `format:check` (prettier), `test` (vitest). |
| `next.config.ts` | Configuração do Next: `cacheComponents`, `partialPrefetching`, loader do Tailwind; **proxy** só de `/api/health`, `/api/portfolio/*`, `/api/auth/*`, `/api/imports/*`, `/api/account/*`, `/api/trades/*`, `/api/income/*`, `/api/phone-notices/*`, `/api/assets/*`, `/api/allocation/*`, `/api/holdings/*`, `/api/reserve/*` e `/api/corporate-events/*` para a API (`API_URL`, padrão `http://localhost:8000`), esperando a resposta por até 90 s (`experimental.proxyTimeout`, para os envios de até 100 notas em PDF); headers de segurança em todas as páginas (CSP, com `manifest-src 'self'` e `worker-src 'none'` porque não há service worker, `nosniff`, `no-referrer`, `DENY` em frames, HSTS) e sem `X-Powered-By`. |
| `tsconfig.json` | TypeScript estrito, alias `@/*` → `src/*`, plugin do Next. |
| `eslint.config.mjs` | ESLint com as regras `core-web-vitals` e `typescript` do Next; ignora `.next/`, `out/`, `build/`. |
| `vitest.config.ts` | Vitest com o mesmo atalho `@/` → `src/` do tsconfig, para testar componentes que o usam. |
| `.prettierrc.json` | Prettier com 100 colunas e ordenação de classes Tailwind; em Markdown, `proseWrap: never` deixa compactas (sem alinhar com espaços) as tabelas mais largas que 100 colunas, para uma linha nova não reescrever a tabela inteira e gerar conflito. |
| `.prettierignore` | Arquivos fora da formatação (build, deps, lockfile, tipos gerados). |
| `.gitignore` | Ignorados específicos do Next (gerado pelo create-next-app). |
| `AGENTS.md` | Aviso gerado pelo Next para agentes de IA lerem a documentação da versão instalada. Mantido versionado porque o `next dev` o recria. |

## Comandos (da raiz)

```bash
pnpm dev:web      # http://localhost:3000
pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

Regras: `.claude/rules/frontend.md`. Telas novas: skill `ui-component`.

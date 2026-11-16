# Threat model (STRIDE)

Atualize a cada feature que mude a superfície de ataque (rota pública, upload, conector, acesso remoto, permissões do agente, CI).

## Ativos protegidos

- Credenciais (senha, TOTP, tokens de conectores); PII (CPF, contas, cartões); dados financeiros de cada familiar; chave mestra; segredos do `.env`.

## Fronteiras de confiança

```mermaid
flowchart LR
  U[Navegador/PWA] -->|HTTPS| CF[Cloudflare Access] --> W[Next.js] --> A[API FastAPI] --> DB[(PostgreSQL)]
  A -->|HTTPS| EXT[brapi / Yahoo / Tesouro / BCB]
  A -.->|opt-in| PL[Pluggy]
  A -.->|opt-in| LLM[Claude API]
  DOCS[Documentos de terceiros: notas, OFX, páginas] -.->|lidos pelo agente| CC[Claude Code no repositório]
  CC -->|comandos auto-aprovados| REPO[(repo + .env + banco local)]
```

## Ameaças e mitigações

| STRIDE | Ameaça | Mitigação |
|---|---|---|
| Spoofing | Roubo de sessão/credencial | Argon2id, TOTP, cookie HttpOnly/Secure/SameSite, rate limit, Cloudflare Access |
| Tampering | Alterar lançamentos de outro usuário | `user_id` só da sessão, filtro no repositório, teste de isolamento por endpoint |
| Tampering | Arquivo malicioso no upload (XXE, zip bomb, PDF) | Limite de tamanho, magic bytes, `defusedxml`, parse fora do request |
| Tampering | Upload da prévia da carteira (`POST /portfolio/preview`) sem login | Rota registrada só em `local`/`test` (404 em staging/prod, testado); tipo pelo conteúdo (`PK` do .xlsx) e extensão; openpyxl somente leitura com `defusedxml` (verificado por teste); números e tickers validados; qualquer falha de leitura vira erro genérico, sem trecho do arquivo em log ou resposta; nada é gravado pela aplicação (o Starlette pode usar arquivo temporário acima de 1 MB, descartado ao fim do request) |
| DoS | Corpo enorme ou chunked no upload | `BodySizeLimitMiddleware` recusa com 413 pelo `Content-Length` e pela contagem do stream, antes do parse (testado) |
| DoS | .xlsx zip bomb / planilha com milhões de linhas | Inspeção do zip antes de abrir (≤ 20 MB descomprimidos, razão ≤ 100, ≤ 200 membros); máximo de 50 mil linhas e 40 colunas lidas |
| DoS | Parse pesado travando a API | Handler síncrono (`def`) roda no threadpool, fora do event loop |
| Info disclosure | API inteira exposta pela origem web | Rewrite do Next só para `/api/portfolio/*`; web e API escutam só em 127.0.0.1; CSP e headers de segurança na web |
| Spoofing | Força bruta / enumeração no login | Argon2id; mensagem única e tempo constante para e-mail inexistente; 5 falhas em 15 min → 429 por e-mail |
| Spoofing | Roubo ou reuso de sessão | Token de 256 bits só em cookie HttpOnly + SameSite=Lax (Secure fora do local); banco guarda só o SHA-256; logout apaga a sessão; expira em 30 dias |
| Elevation | Usuário lendo/alterando dados de outro | `user_id` só da sessão; repositórios sempre filtram por `user_id`; recurso alheio = 404; testes de isolamento com banco real |
| Elevation | Cadastro aberto quando exposto | `POST /auth/register` só em local/test (403 em staging/prod); contas da família virão por convite |
| Info disclosure | Valores em erro do banco/log | Engine com `hide_parameters`; erros de domínio genéricos |
| Repudiation | Familiar nega alteração | Auditoria de mutações (quem, quando, o quê) |
| Info disclosure | Vazamento de PII por log/erro/backup | Redação de PII no formatter (inclui tracebacks e uvicorn), erros genéricos, AES-GCM, backups com `age` |
| Info disclosure | Documentação da API exposta em produção | `/docs`, `/redoc`, `/openapi.json` desligados em staging/prod |
| Info disclosure | Subir em produção com segredo vazio/fraco | Fail-fast em `Settings` para staging/prod (chave de 32 bytes, segredo ≥ 32, senha do banco) |
| Info disclosure | Dados enviados a terceiros | Pluggy/LLM desligados por padrão, opt-in por usuário, mínimo necessário |
| Info disclosure | Composição da carteira revelada ao buscar cotações | Opt-in por envio (`?quotes=true`, caixa desmarcada por padrão); só o ticker sai, sem quantidade nem valor; cookies do provedor descartados (sem correlação entre consultas), `trust_env=False`, User-Agent genérico (ADR 0003) |
| DoS / abuso | Upload com milhares de tickers dispara chamadas ao Yahoo (bloqueio do IP, request preso) | Máximo de 100 tickers por envio, prazo total de 8 s, cache de falhas, executor compartilhado de 6 threads |
| Tampering | Resposta hostil ou absurda do provedor (NaN, Infinity, preço negativo/gigante, gzip bomb) | JSON com `parse_float=Decimal` e constantes recusadas; preço em (0, 10^9), horário plausível; leitura em stream limitada a 1 MB; falha vira "sem cotação"; rota converte erro de cálculo em 422 |
| Elevation | Site de terceiros dispara a prévia/cotações no localhost (CSRF) | Header `X-Carteira-Client` obrigatório (preflight) e recusa de `Sec-Fetch-Site: cross-site` |
| Info disclosure | Segredo commitado | gitleaks (pre-commit + CI), `.env` ignorado, deny de leitura para o Claude |
| Elevation | Prompt injection em documento de terceiro faz o agente rodar comando auto-aprovado com flags perigosas (`git log --output`, `git diff --no-index`, `uv sync --index-url`) | Allowlist sem prefixos abertos para git/uv (**pendente**, ver revisão 2026-11-12); hook com `uv run --no-sync`; deny de segredos; revisão humana de comandos |
| DoS | Brute force e importações em massa | Rate limit e jobs em background (quando houver login e importação persistida) |
| Elevation | Usuário comum acessando visão familiar sem convite | Permissão explícita, só leitura, auditada |
| Supply chain | Dependência ou action comprometida | Lockfiles, pip-audit, pnpm audit, Dependabot, Trivy, actions fixadas por SHA de commit, imagens por digest |

## Riscos aceitos

- `APP_ENV` tem padrão `local`: uma instância exposta (ex.: túnel) sem `APP_ENV=prod` deixaria a prévia sem login acessível. Mitigação pendente: definir `APP_ENV` explicitamente no deploy (runbook do túnel) e no `.env.example` (edição manual do dono; o agente não lê nem edita `.env*`).
- Sem rate limit na prévia enquanto ela for só local.

- Valores monetários não cifrados campo a campo (necessários para agregação); mitigados por disco cifrado e isolamento.
- `minimatch` com GHSA-g3hv-75wg-m249 (moderado, ReDoS) só na cadeia de dev do ESLint; abaixo do limite `high` do CI.
- Redação de log não mascara números de conta com menos de 12 dígitos; a regra principal é não logar PII.

## Histórico de revisões

| Data | Escopo | Resultado |
|---|---|---|
| 2026-11-13 | `security-auditor` nas cotações (Yahoo, opt-in) | 0 crítico/alto; 4 médios corrigidos (limite de tickers, prazo total, validação da resposta do terceiro, CSRF) e 5 baixos corrigidos (cookies, User-Agent, leitura em stream, cache LRU, Decimal sem passar por float). |
| 2026-11-13 | `security-auditor` na prévia da carteira (upload CSV/Excel) | 0 crítico/alto; 4 médios corrigidos (limite de corpo antes do parse, zip bomb, parse fora do event loop, exceções que viravam 500 e logavam trecho do arquivo) e 4 baixos corrigidos (ticker validado, rewrite em allowlist + bind em 127.0.0.1, teste do defusedxml, headers de segurança). Pendente: `APP_ENV` explícito no deploy. |
| 2026-11-12 | `/security-review` do projeto inteiro (fundação) + CI de segurança | 1 achado **médio**: allowlist do `.claude/settings.json` com prefixos `git diff/log/show` e `uv sync` permite escrita/leitura arbitrária e build remoto sem confirmação → **pendente de aplicação pelo dono** (o agente não altera as próprias permissões). Corrigidos: CVEs HIGH do zlib na imagem, pins de actions por SHA de commit, imagem do semgrep por digest, hook com `--no-sync`, `.dockerignore` em todos os níveis, fail-fast de segredos, `/docs` só em local, redação de tracebacks e logs do uvicorn. |

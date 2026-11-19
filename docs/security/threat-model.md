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
| Tampering | Lançamento ou provento manual deixando o ledger inconsistente | Toda mudança trava o usuário e revalida o ledger inteiro; erro desfaz a transação. Importados só saem desfazendo a importação (409). Exceções deliberadas: excluir um investimento por valor apaga também os movimentos importados dele (e reimportar o mesmo arquivo responde "já importado"; para recuperar, desfazer e importar de novo), e o custo por ação de um evento importado pode ser informado (o extrato não traz) |
| Info disclosure | Valores do usuário no log via erro de banco | Casas decimais e datas validadas antes do banco (422); `IntegrityError`/`DataError` viram 409 genérico e o log guarda só o nome da constraint, sem o DETAIL do PostgreSQL |
| Tampering | Ativo "fantasma" (espaço, caractere invisível, largura total) | `normalize_ticker` exige código ASCII de 1 a 12 caracteres em todos os caminhos |
| Info disclosure | Cotações de outra pessoa no mesmo navegador | O opt-in de cotações é zerado ao sair ou quando a sessão expira; quem entrar depois decide de novo. Aceito: o cache de cotações (60 s) é do processo, então o tempo de resposta pode indicar que alguém da família consultou o mesmo ticker (uso familiar) |
| Info disclosure | Valor do aporte em log de acesso | `POST /allocation/plan` leva o valor no corpo, nunca na URL (URLs aparecem nos logs do uvicorn) |
| Tampering | Alterar lançamentos de outro usuário | `user_id` só da sessão, filtro no repositório, teste de isolamento por endpoint |
| Tampering | Arquivo malicioso no upload (XXE, zip bomb, PDF) | Limite de tamanho, magic bytes, `defusedxml`, parse fora do request |
| Tampering | Upload da prévia da carteira (`POST /portfolio/preview`) sem login | Rota registrada só em `local`/`test` (404 em staging/prod, testado); tipo pelo conteúdo (`PK` do .xlsx) e extensão; openpyxl somente leitura com `defusedxml` (verificado por teste); números e tickers validados; qualquer falha de leitura vira erro genérico, sem trecho do arquivo em log ou resposta; nada é gravado pela aplicação (o Starlette pode usar arquivo temporário acima de 1 MB, descartado ao fim do request) |
| DoS | Corpo enorme ou chunked no upload | `BodySizeLimitMiddleware` recusa com 413 pelo `Content-Length` e pela contagem do stream, antes do parse (testado) |
| DoS | .xlsx zip bomb / planilha com milhões de linhas | Inspeção do zip antes de abrir (≤ 20 MB descomprimidos, razão ≤ 100, ≤ 200 membros); máximo de 50 mil linhas e 40 colunas lidas; linhas **percorridas** limitadas a 60 mil (arquivo esparso com a linha 10^12 não prende a API), célula acima de 256 caracteres e `sharedStrings.xml` acima de 5 MB viram erro de arquivo; texto numérico acima de 48 caracteres é recusado antes de qualquer conta |
| DoS | Parse pesado travando a API | Handler síncrono (`def`) roda no threadpool, fora do event loop |
| Info disclosure | API inteira exposta pela origem web | Rewrite do Next só para `/api/portfolio/*`, `/api/auth/*`, `/api/imports/*`, `/api/account/*`, `/api/trades/*`, `/api/income/*`, `/api/assets/*`, `/api/allocation/*`, `/api/holdings/*`, `/api/reserve/*` e `/api/corporate-events/*` (sem `/docs`); web e API escutam só em 127.0.0.1; CSP e headers de segurança na web |
| Spoofing | Força bruta / enumeração no login | Argon2id; mensagem única e tempo constante para e-mail inexistente; limite atômico de 5 tentativas por (e-mail, IP) e 20 por IP em 15 min (spraying), tudo-ou-nada (IP bloqueado não cria chave nova, então não dá para inflar o limitador e descartar contadores), com no máximo 10 mil chaves em memória; login certo de outro lugar não fica bloqueado (sem lockout direcionado). Pendente: 2FA TOTP; ao expor pelo túnel, usar o IP real (`CF-Connecting-IP`) e rate limit no Cloudflare |
| DoS | Logins em massa esgotando memória (Argon2 ~64 MiB por hash) | No máximo 4 hashes simultâneos; excedente recebe 503 em até 2 s |
| Spoofing | Roubo ou reuso de sessão | Token de 256 bits só em cookie HttpOnly + SameSite=Lax (Secure fora do local); banco guarda só o SHA-256; logout apaga a sessão; expira em 30 dias; **sair dos outros dispositivos** (`POST /account/sessions/revoke-others`) derruba as sessões de aparelho perdido ou emprestado e **exige a senha** (só o cookie roubado não basta para expulsar o dono em loop) |
| Tampering | Apagar a conta por clique acidental, CSRF ou sessão roubada | `POST /account/delete` exige a senha atual **e** a palavra `APAGAR`; header anti-CSRF; 5 tentativas de senha por usuário em 15 min, somando revoke e delete, num limitador **separado do login** (um flood de logins não descarta o contador, testado); advisory lock do usuário antes de apagar (importação concorrente não vira 500); log com `user_id`, sem e-mail; exclusão real em cascata, sem carência (decisão em `docs/plans/2026-11-16-lgpd-account.md`) |
| Info disclosure | Exportação de dados vazando segredos ou dados de outra pessoa | Export só do usuário da sessão (v3: inclui eventos, investimentos por valor com movimentos e metas da reserva), sem hash de senha, hash de token, `dedupe_key` nem `source_ref` (testado); `Cache-Control: no-store`; GET exige o header anti-CSRF (outro site não dispara o download). Residual: com uma sessão roubada dá para exportar tudo sem pedir a senha (os mesmos dados já saem por `/portfolio` e `/imports`); pedir a senha e limitar a frequência antes de expor pelo túnel |
| Elevation | Usuário lendo/alterando dados de outro | `user_id` só da sessão; repositórios sempre filtram por `user_id`; recurso alheio = 404; testes de isolamento com banco real |
| Elevation | Cadastro aberto quando exposto | Fechado por padrão: 403 em staging/prod; no local só a primeira conta, ou todas com `ALLOW_REGISTRATION=true`; limite por IP; contas da família virão por convite |
| Tampering | Importações concorrentes deixando o ledger inconsistente | Advisory lock por usuário durante importar/desfazer (`pg_advisory_xact_lock`) |
| Info disclosure | Valores em erro do banco/log | Engine com `hide_parameters`; erros de domínio genéricos; corridas de cadastro e de valores fora das colunas tratadas antes do banco (o `DETAIL` de violação de constraint não é coberto por `hide_parameters`) |
| Info disclosure | Site externo abrindo `/portfolio?quotes=true` com o cookie (envia tickers sem opt-in) | `quotes=true` exige o header anti-CSRF |
| Repudiation | Familiar nega alteração | Auditoria de mutações em `audit_events` (importar, desfazer, lançamentos, proventos, eventos e custo informado, investimentos por valor e movimentos, meta da reserva, classes, metas, sessões revogadas), por usuário e sem valores; visível em `GET /account/activity` e na exportação. Pendente: IP de origem e trilha de leitura |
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
| DoS | Importações em massa / conta gigante | Upload ≤ 2 MB e ≤ 50 mil linhas, inserção em lotes; teto por conta de 50 mil lançamentos, 50 mil proventos, 10 mil eventos, 500 investimentos por valor e 50 mil movimentos (422 acima). Extrato montado para ser lento (milhares de linhas no mesmo ativo e quantidade): pareamento do empréstimo e casamento entre fontes por índice e busca binária (testado), e a decisão candidato a candidato da importação tolerante tem um orçamento de trabalho para a importação inteira, somado entre os ativos (acima dele, recusa com mensagem); a separação por ativo é feita numa passada só; os tetos por conta (inclusive investimentos novos de renda fixa) são conferidos antes do trabalho pesado; células numéricas passam pelos mesmos limites do texto (infinito, NaN e números gigantes viram erro de linha). Pendente: paginação de `GET /trades` e `GET /income`, rate limit de importação por usuário e `statement_timeout` no PostgreSQL |
| Tampering | Extrato de Movimentação que começa no meio do histórico ou com empréstimo de ações gera carteira errada sem aviso | Saída e volta do empréstimo pareadas e ignoradas; o que não fecha com o ledger salvo é recusado com linha e motivo (um lançamento salvo nunca é descartado); o mesmo negócio de outra fonte não duplica; bonificação e subscrição sem custo ficam marcadas (`cost_pending`) na posição; desfazer a importação apaga tudo o que ela trouxe (ADR 0004) |
| Info disclosure | Número de conta digitado no nome ou na instituição de um investimento por valor (texto livre, P2) | A tela pede para não colocar; o servidor recusa (422) agência, conta, CPF e números no formato `12345-6`, então o nome copiado na auditoria não leva dado bancário; os campos não vão para log; sem caracteres de controle e até 80 caracteres. O nome de investimento importado vem do Produto da B3, já sem caracteres invisíveis ou de controle (NFKC). Movimento só aponta para investimento do mesmo usuário (FK composta `(user_id, holding_id)`). Os rótulos das linhas ignoradas (até 60 caracteres do arquivo) voltam na resposta da importação, só para o próprio usuário |
| Elevation | Usuário comum acessando visão familiar sem convite | Permissão explícita, só leitura, auditada |
| Supply chain | Dependência ou action comprometida | Lockfiles, pip-audit, pnpm audit, Dependabot, Trivy, actions fixadas por SHA de commit, imagens por digest |

## Riscos aceitos

- **LGPD:** exportar, apagar a conta e sair dos outros dispositivos existem (2026-11-16). A exclusão é imediata e definitiva, sem carência; backups antigos (quando existirem) ainda guardarão a conta até expirarem, o que deve constar no aviso de privacidade.
- `APP_ENV` padrão `local`: o cadastro já é fechado por padrão, mas `/docs`, a prévia sem login e o cookie sem `Secure` (sem proxy https) dependem de `APP_ENV=prod` no deploy.

- `APP_ENV` tem padrão `local`: uma instância exposta (ex.: túnel) sem `APP_ENV=prod` deixaria a prévia sem login acessível. Mitigação pendente: definir `APP_ENV` explicitamente no deploy (runbook do túnel) e no `.env.example` (edição manual do dono; o agente não lê nem edita `.env*`).
- Sem rate limit na prévia enquanto ela for só local.

- Valores monetários não cifrados campo a campo (necessários para agregação); mitigados por disco cifrado e isolamento.
- `minimatch` com GHSA-g3hv-75wg-m249 (moderado, ReDoS) só na cadeia de dev do ESLint; abaixo do limite `high` do CI.
- Redação de log não mascara números de conta com menos de 12 dígitos; a regra principal é não logar PII.

## Histórico de revisões

| Data | Escopo | Resultado |
|---|---|---|
| 2026-11-19 | `security-auditor` + `code-reviewer` em renda fixa e outros, reserva, eventos e extrato de Movimentação completo | Segurança: 0 crítico/alto; 1 médio corrigido (importação tolerante ainda quadrática com muitos ativos e teto por ativo: separação numa passada e orçamento único por importação; tetos antes do trabalho pesado) e 4 baixos corrigidos (células numéricas fora dos limites, número de conta no nome e na auditoria, Produto com caracteres invisíveis, FK composta dos movimentos). Código: 2 altos corrigidos (saldo inicial contado como rendimento; renda fixa ignorando Entrada/Saída) e médios corrigidos (casamento por soma e em ordem de data, data do pregão quando a Negociação chega depois, aviso de possível duplicata, base da reserva só com saldo informado, `cost_pending` nas vendas, ordem fixa de eventos, grupamento que não reduz recusado, desfazer apagando só os investimentos tocados). Pendentes: rate limit de importação por usuário, importação fora do request, `statement_timeout` e reavaliar recusas de extratos já importados sem desfazer. |
| 2026-11-17 | `security-auditor` + `code-reviewer` na central de investimentos (lançamentos, proventos, Excel de Movimentação, classes, metas, auditoria) | 0 crítico/alto; 3 médios corrigidos (planilha esparsa ou com célula gigante prendendo a API, conta sem teto de itens) e baixos corrigidos (escala e datas validadas antes do banco, 409 genérico sem DETAIL no log, ticker estrito, trava nas metas, opt-in de cotações zerado ao sair, exportação com toda a atividade). Pendentes: paginação das listas e rate limit por usuário; aceito: cache de cotações compartilhado. |
| 2026-11-16 | `security-auditor` na LGPD (exportar, apagar conta, sair dos outros dispositivos) | 0 crítico/alto; 2 médios corrigidos (revoke sem senha permitia que uma sessão roubada derrubasse o dono em loop; o contador de senha do delete podia ser descartado inflando o limitador de login, que também gravava chave com o IP já bloqueado) e 3 de 4 baixos corrigidos (lock antes de apagar, log das ações, download no Safari). Aceito: export sem pedir a senha de novo (registrado acima). |
| 2026-11-16 | `security-auditor` no login e na persistência | 0 crítico/alto; 4 médios corrigidos (DoS de memória pelo Argon2, limitador sem teto, cadastro aberto por padrão, lockout direcionado/spraying) e 7 de 8 baixos corrigidos (corrida no limitador, cotações via GET sem anti-CSRF, corridas de importação/cadastro, importações concorrentes, lotes no INSERT, limites das colunas, caracteres de controle). Pendente: LGPD (exportar/apagar), revogação de sessões e auditoria de mutações. |
| 2026-11-13 | `security-auditor` nas cotações (Yahoo, opt-in) | 0 crítico/alto; 4 médios corrigidos (limite de tickers, prazo total, validação da resposta do terceiro, CSRF) e 5 baixos corrigidos (cookies, User-Agent, leitura em stream, cache LRU, Decimal sem passar por float). |
| 2026-11-13 | `security-auditor` na prévia da carteira (upload CSV/Excel) | 0 crítico/alto; 4 médios corrigidos (limite de corpo antes do parse, zip bomb, parse fora do event loop, exceções que viravam 500 e logavam trecho do arquivo) e 4 baixos corrigidos (ticker validado, rewrite em allowlist + bind em 127.0.0.1, teste do defusedxml, headers de segurança). Pendente: `APP_ENV` explícito no deploy. |
| 2026-11-12 | `/security-review` do projeto inteiro (fundação) + CI de segurança | 1 achado **médio**: allowlist do `.claude/settings.json` com prefixos `git diff/log/show` e `uv sync` permite escrita/leitura arbitrária e build remoto sem confirmação → **pendente de aplicação pelo dono** (o agente não altera as próprias permissões). Corrigidos: CVEs HIGH do zlib na imagem, pins de actions por SHA de commit, imagem do semgrep por digest, hook com `--no-sync`, `.dockerignore` em todos os níveis, fail-fast de segredos, `/docs` só em local, redação de tracebacks e logs do uvicorn. |

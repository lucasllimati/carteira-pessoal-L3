# Threat model (STRIDE)

Atualize a cada feature que mude a superfície de ataque (rota pública, upload, conector, acesso remoto).

## Ativos protegidos
- Credenciais (senha, TOTP, tokens de conectores); PII (CPF, contas, cartões); dados financeiros de cada familiar; chave mestra.

## Fronteiras de confiança
```mermaid
flowchart LR
  U[Navegador/PWA] -->|HTTPS| CF[Cloudflare Access] --> W[Next.js] --> A[API FastAPI] --> DB[(PostgreSQL)]
  A -->|HTTPS| EXT[brapi / Yahoo / Tesouro / BCB]
  A -.->|opt-in| PL[Pluggy]
  A -.->|opt-in| LLM[Claude API]
```

## Ameaças e mitigações

| STRIDE | Ameaça | Mitigação |
|---|---|---|
| Spoofing | Roubo de sessão/credencial | Argon2id, TOTP, cookie HttpOnly/Secure/SameSite, rate limit, Cloudflare Access |
| Tampering | Alterar lançamentos de outro usuário | `user_id` só da sessão, filtro no repositório, teste de isolamento por endpoint |
| Tampering | Arquivo malicioso no upload (XXE, zip bomb, PDF) | Limite de tamanho, magic bytes, `defusedxml`, parse fora do request |
| Repudiation | Familiar nega alteração | Auditoria de mutações (quem, quando, o quê) |
| Info disclosure | Vazamento de PII por log/erro/backup | Redação de PII no log, erros genéricos, AES-GCM, backups com `age` |
| Info disclosure | Dados enviados a terceiros | Pluggy/LLM desligados por padrão, opt-in por usuário, mínimo necessário |
| Info disclosure | Segredo commitado | gitleaks (pre-commit + CI), `.env` ignorado, deny de leitura para o Claude |
| DoS | Importações enormes / brute force | Limites de upload, rate limit, jobs em background |
| Elevation | Usuário comum acessando visão familiar sem convite | Permissão explícita, só leitura, auditada |
| Supply chain | Dependência comprometida | Lockfiles, pip-audit, pnpm audit, Dependabot, Trivy |

## Riscos aceitos
- Valores monetários não cifrados campo a campo (necessários para agregação); mitigados por disco cifrado e isolamento.

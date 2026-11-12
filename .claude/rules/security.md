---
paths:
  - "apps/api/src/carteira/api/**"
  - "apps/api/src/carteira/core/**"
  - "apps/api/src/carteira/adapters/**"
  - "apps/web/src/**"
  - "docker-compose*.yml"
  - "**/Dockerfile"
---

# Segurança e privacidade

## Autorização
- Todo endpoint (exceto `/health` e auth) exige usuário autenticado via dependência `current_user`.
- `user_id` vem **sempre** da sessão, nunca do corpo/query/path.
- Recurso de outro usuário: responder 404 (não revelar existência).
- Visão familiar: permissão explícita, só leitura, registrada em auditoria.

## Autenticação
- Senha: Argon2id; mínimo 12 caracteres; checar contra lista de senhas vazadas comuns.
- 2FA TOTP; segredo TOTP cifrado.
- Sessão em cookie `HttpOnly`, `Secure`, `SameSite=Lax`; CSRF token em mutações.
- Rate limit em login, reset de senha e importação.

## Criptografia
- Campo a campo (AES-256-GCM, envelope com chave por usuário): CPF, número de conta/cartão, tokens de conectores, segredo TOTP, arquivos importados.
- Chave mestra só em variável de ambiente/secret; nunca no banco, repo ou log.
- Nunca implementar primitiva criptográfica; usar `cryptography` (AEAD) e `argon2-cffi`.

## Entrada e saída
- Validar todo input com Pydantic (tamanho, formato, enum).
- Upload: limite de tamanho, checagem de tipo real (magic bytes), nome de arquivo nunca usado no path, processamento fora do request se pesado.
- Parser de XML/OFX com proteção contra XXE (`defusedxml`).
- Erros ao cliente sem stack trace, SQL ou PII.
- Headers: CSP restrita, HSTS, `X-Content-Type-Options`, `Referrer-Policy`.

## Segredos e dados
- Nada de segredo em código, fixture, log, URL ou mensagem de commit.
- Dados reais nunca saem da máquina do usuário sem opt-in (Pluggy, LLM).
- LGPD: usuário pode exportar e apagar todos os seus dados.
- Mudança aqui: rodar `/security-check` e atualizar `docs/security/threat-model.md` se mudar superfície de ataque.

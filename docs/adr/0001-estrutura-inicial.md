# 0001. Estrutura inicial do projeto

- **Status:** Aceito
- **Data:** 2026-11-12
- **Decisores:** Lucas Lima

## Contexto

Projeto pessoal para consolidar investimentos (BR e exterior), proventos, IR/DARF/IRPF e finanças do dia a dia, inspirado em Investidor10, StatusInvest e Mobills. Começa com um usuário e depois atende familiares. Os dados são financeiros e pessoais (CPF, contas). O uso será pelo navegador, depois também pelo celular. O template original sugeria Databricks/PySpark/Azure, o que é desproporcional para o volume de dados de uma família.

## Decisão

**Produto**

- Multiusuário desde o início, com isolamento por `user_id`; visão familiar consolidada (só leitura, por convite) na fase 3.
- Web responsiva como PWA; app nativo só se o PWA não bastar.
- Execução local (Docker Compose); acesso remoto depois via Cloudflare Tunnel + Cloudflare Access, sem porta aberta.

**Stack**

- Monorepo: `apps/api` (Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2), `apps/web` (Next.js 16, React 19, TS, Tailwind, shadcn/ui), PostgreSQL 16.
- uv (workspace Python) e pnpm (workspace JS). Jobs agendados com APScheduler no início.
- Arquitetura em camadas: domínio puro → casos de uso → adaptadores (persistência, conectores, dados de mercado) → API.

**Dados**

- Ledger de lançamentos como fonte da verdade; posições, preço médio, proventos elegíveis e IR são derivados e recalculáveis a partir de uma data.
- Importação em camadas raw → parsed → ledger, idempotente por `dedupe_key` e hash de arquivo.
- Fontes: Excel da Área do Investidor B3, template próprio (BR/exterior), OFX, notas SINACOR (PDF, com taxas), Pluggy/Open Finance (opt-in); mercado: brapi, Yahoo/yfinance, Tesouro Transparente, BCB SGS e PTAX. Scraping de terceiros está proibido.
- Dinheiro em `Decimal`/`NUMERIC` com moeda; instantes em UTC; datas de negócio em `America/Sao_Paulo`; câmbio datado.

**Fiscal**

- O motor **calcula** IR por categoria, com regras versionadas por vigência e fonte legal, casos documentados e testes marcados `fiscal`. A saída sempre traz o aviso para conferir com um contador.

**Segurança**

- Argon2id + TOTP; sessão em cookie HttpOnly/Secure + CSRF.
- AES-256-GCM com envelope (chave por usuário) para PII, tokens e arquivos importados (retenção de 90 dias); disco cifrado no host; backups cifrados com `age`.
- Gates: gitleaks, ruff-bandit, semgrep, pip-audit, pnpm audit, Trivy, ZAP semanal e teste de isolamento por endpoint.
- Categorização por LLM só com opt-in e sem enviar valor/conta.

**Processo**

- Conventional Commits com corpo detalhado, PR obrigatório, release-please.
- Fluxo superpowers (brainstorming → plano → TDD → verificação → review).
- Claude Code: CLAUDE.md mínimo, regras por caminho, skills sob demanda, subagentes para review/teste/segurança/fiscal/exploração.

## Alternativas consideradas

| Alternativa                        | Por que não                                                                                                          |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Databricks + PySpark + Azure       | Custo e complexidade desproporcionais ao volume; dificulta rodar local e o uso pela família                          |
| Streamlit/Reflex (só Python)       | UX limitada para app financeiro mobile e multiusuário                                                                |
| Next.js full-stack + Prisma        | Ecossistema mais fraco para cálculo decimal, parsing de PDF/OFX/XLSX e dados de mercado                              |
| SQLite                             | Concorrência e recursos (MERGE, janelas, `NUMERIC` estrito, testes de integração fiéis) inferiores para multiusuário |
| Scraping Investidor10/StatusInvest | Viola termos de uso e é frágil                                                                                       |
| Só importação manual (sem Pluggy)  | Mantido como plano B; o Pluggy entra como conector opcional                                                          |

## Consequências

- **Positivas:** domínio testável e independente de framework; recálculo confiável; segurança desde a fundação; baixo custo.
- **Negativas / custos:** duas linguagens no monorepo; a infraestrutura de criptografia e auth é responsabilidade nossa; as regras fiscais exigem manutenção anual.
- **Revisar quando:** abrir para pessoas fora da família, precisar de app nativo, o volume exigir fila dedicada ou houver mudança fiscal relevante.

## Pendências registradas

- ~~Lista de corretoras usadas (BR e exterior) para priorizar os parsers de nota.~~ Resolvido no [ADR 0002](0002-conectores-por-corretora.md).
- Validar termos e limites atuais do Pluggy para uso pessoal.
- Validar contra a fonte oficial todas as regras marcadas `confirmar` na skill `tax-rules`.

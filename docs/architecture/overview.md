# Arquitetura: visão geral

```mermaid
flowchart TB
  subgraph web[apps/web - Next.js]
    UI[Telas] --> CLI["lib/api.ts (via /api/*)"]
  end
  subgraph api[apps/api - FastAPI]
    R[api: rotas + auth] --> UC[application: casos de uso]
    UC --> D[domain: posição, PM, proventos, IR, finanças]
    UC --> P[(adapters/persistence)]
    UC --> C[adapters/connectors: B3, notas SINACOR, modelo CSV, OFX, planilha]
    UC --> M[adapters/market_data: Yahoo, BCB, B3, CVM]
    J[tarefa periódica: limpeza da autenticação] --> UC
  end
  ADM[carteira.admin: convite, redefinição, limpeza, backup] --> UC
  CLI -->|HTTP JSON, cookie de sessão| R
  P --> DB[(PostgreSQL)]
```

- A web fala só com `/api/*`, que o Next repassa para a API (`next.config.ts`); o cookie de sessão é do mesmo site e HttpOnly.
- Provedores de mercado só com opt-in e só com os códigos dos ativos (ADR 0003, 0011 e 0012). Previstos e ainda não implementados: brapi e Tesouro Transparente. A Pluggy (Open Finance, ADR 0046) lê contas e cartões com as chaves de cada pessoa, que liga em Finanças → Bancos.
- Dentro da API rodam sozinhos os avisos no celular, o backup do dia (se configurado) e a limpeza de sessões, desafios, links e convites vencidos e da auditoria fora da retenção (`api/maintenance.py`, `AUTH_CLEANUP_INTERVAL_MINUTES`). O backup também pode ser agendado fora, no Windows (runbook `backup-restore.md`).

## Fluxo de importação

```mermaid
sequenceDiagram
  actor U as Usuário
  participant API
  participant Conn as Conector
  participant DB
  U->>API: upload (XLSX/CSV da B3 ou modelo; OFX/planilha em Finanças; PDF de nota)
  API->>Conn: parse em memória (o arquivo não é guardado; só nome mascarado e SHA-256)
  Conn-->>API: linhas válidas + erros por linha
  alt Finanças e notas em PDF
    API-->>U: pré-visualização (novas / duplicadas / erros)
    U->>API: confirmar
  end
  API->>DB: ledger (upsert por dedupe_key), na trava da pessoa
  API->>API: revalida o ledger dos ativos tocados
  Note over API,DB: posição, PM, IR e patrimônio são recalculados a cada leitura
```

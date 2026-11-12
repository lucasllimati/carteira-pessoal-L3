# Arquitetura: visão geral

```mermaid
flowchart TB
  subgraph web[apps/web - Next.js PWA]
    UI[Telas] --> CLI[Cliente tipado OpenAPI]
  end
  subgraph api[apps/api - FastAPI]
    R[api: rotas + auth] --> UC[application: casos de uso]
    UC --> D[domain: posição, PM, proventos, IR]
    UC --> P[(adapters/persistence)]
    UC --> C[adapters/connectors: B3, OFX, notas, template, Pluggy]
    UC --> M[adapters/market_data: brapi, Yahoo, Tesouro, BCB]
    J[jobs agendados] --> UC
  end
  CLI -->|HTTPS JSON| R
  P --> DB[(PostgreSQL)]
```

## Fluxo de importação

```mermaid
sequenceDiagram
  actor U as Usuário
  participant API
  participant Conn as Conector
  participant DB
  U->>API: upload (XLSX/OFX/PDF)
  API->>DB: raw cifrado + hash (import pendente)
  API->>Conn: parse
  Conn-->>API: linhas válidas + erros
  API-->>U: pré-visualização (novas / duplicadas / erros)
  U->>API: confirmar
  API->>DB: ledger (upsert por dedupe_key) + conciliação
  API->>API: recompute(user, since=menor data)
```

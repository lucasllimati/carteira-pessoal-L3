# <Domínio>

```mermaid
erDiagram
    users ||--o{ transactions : "possui"
    assets ||--o{ transactions : "referencia"
```

## `<tabela>`

<Uma linha: o que cada registro representa.>

| Coluna | Tipo | Nulo | PII | Descrição |
| --- | --- | --- | --- | --- |
| id | UUID | não | P3 | Identificador |
| user_id | UUID | não | P3 | Dono do registro |
| ... |  |  |  |  |

- **Chaves/únicos:** `uq_<tabela>__user_id_dedupe_key`
- **Origem:** conector(es) que escrevem nesta tabela
- **Derivados:** o que é recalculado a partir dela

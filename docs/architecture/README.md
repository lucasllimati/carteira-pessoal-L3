# docs/architecture: arquitetura

| Arquivo | Conteúdo |
| --- | --- |
| `modelo-de-dados.md` | Dicionário de dados e diagrama ER das tabelas `users`, `sessions`, `imports` e `trades` (tipos, PII, chaves, origem e derivados). |
| `identidade-visual.md` | Identidade "mata e ipê" da web: paleta (claro e escuro), tipografia, onde o acento aparece, padrões de tela e o que evitar. |
| `overview.md` | Diagrama de componentes (web → API → domínio/adaptadores → PostgreSQL e provedores) e diagrama de sequência da importação (upload → raw cifrado → parse → pré-visualização → ledger → recálculo). |

Para a visão de processo (desenvolvimento, CI, segurança, documentação), veja [../fluxos.md](../fluxos.md).

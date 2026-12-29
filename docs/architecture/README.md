# docs/architecture: arquitetura

| Arquivo                  | Conteúdo                                                                                                                                                                                                                    |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `modelo-de-dados.md`     | Dicionário de dados e diagrama ER de todas as tabelas, até a migração 0039 (tipos, PII, chaves, origem, derivados e exportação LGPD). Fica aqui porque o `.claude/settings.json` bloqueia a leitura de `data/`.             |
| `identidade-visual.md`   | Identidade "mata e ipê" da web: paleta (claro e escuro), tipografia, onde o acento aparece, padrões de tela e o que evitar.                                                                                                 |
| `textos-da-interface.md` | Glossário de UI: plurais sem "(s)" (`lib/plural.ts`), que palavra usar (lançamento, compra/venda, Negociação e Movimentação só como nomes dos relatórios da B3, negócio, provento) e como escrever botões, avisos e erros.  |
| `overview.md`            | Diagrama de componentes (web → API → domínio/adaptadores → PostgreSQL e provedores) e diagrama de sequência da importação (upload lido na memória → parse → pré-visualização → ledger → derivados recalculados na leitura). |

Para a visão de processo (desenvolvimento, CI, segurança, documentação), veja [../fluxos/](../fluxos/README.md).

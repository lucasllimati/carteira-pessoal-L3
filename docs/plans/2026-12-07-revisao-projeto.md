# Revisão do projeto por papéis (2026-12-07)

Resultado de quatro revisões somente leitura (investimentos, UX/UI, dados, QA). Marcado o
que já foi feito neste PR; o resto é fila de trabalho. "Dono" = depende de decisão ou dado
dele (ver [pendências](2026-12-07-pendencias.md)).

## Já feito

- `existing_keys` (negociações e proventos) consulta em lotes de 20.000 chaves (limite de parâmetros do Postgres).
- Modal: botão Fechar com alvo de toque de 44 px no celular e `aria-labelledby` único (`useId`).
- Texto do menu "+" sem citar marca; tela "Abrindo sua carteira…" com `role="status"`.
- Testes de isolamento: apagar importação alheia, meta da reserva e histórico da carteira.
- Testes de borda (QA): `today` às 22h em São Paulo com o dia já virado em UTC (unidade e rota `/market/ptax`, relógio congelado); virada de ano com prejuízo a compensar e venda exatamente no limite da isenção (casos fiscais acoes-005 e acoes-006); TOTP nas bordas do passo de 30 s com relógio controlado; tabelas de entradas de `forms.ts` e `decimal.ts` (Vitest). Nenhum revelou defeito.

## Dados e desempenho

| Gravidade       | Achado                                                                                                                                                                          | Sugestão                                                                                                                                       |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| ~~Alta~~ feito  | ~~`list_ledger` relê o ledger inteiro a cada importação, lançamento, edição e exclusão (até 2 vezes por operação)~~                                                             | Feito: ver "Ledger só dos ativos tocados" abaixo                                                                                               |
| Alta            | Rotas de leitura (histórico, retorno, número mágico, proventos) refazem o cálculo todo                                                                                          | Memoizar por versão do ledger: **não implementado**, ver abaixo; guardar posição por mês (reconstruível) segue aberto                          |
| ~~Média~~ feito | ~~`audit_events` sem retenção; exportação traz tudo~~                                                                                                                           | Feito: retenção de 2 anos (D3, `AUDIT_RETENTION_DAYS`) na limpeza periódica e exportação lida em páginas de 1.000 (`AuditRepository.iter_all`) |
| ~~Média~~ feito | ~~Isolamento de mercado, 2FA e eventos corporativos; importar o mesmo OFX duas vezes e em duas carteiras; virada de ano com prejuízo a compensar e venda no limite da isenção~~ | Feito: testes dos PRs #184 e #187                                                                                                              |
| Média           | `list_ledger_for_tax` lê tudo a cada apuração                                                                                                                                   | Cachear por mês fechado: **não implementado**, ver "Cache da apuração por mês fechado" abaixo                                                  |
| Baixa           | Conferir índices `CONCURRENTLY` nas migrações em tabelas grandes; passo mensal de restauração no runbook de backup                                                              | **Feito:** nenhuma usa (`migrations/README.md`); lembrete no runbook                                                                           |

### Ledger só dos ativos tocados (feito)

- Importar negociações, desfazer importação, lançar e excluir evento conferem só os ativos
  tocados (`revalidate`), como já faziam os lançamentos manuais e as notas: uma leitura
  (`list_ledger_of_tickers`, duas consultas com `ticker = ANY(:array)`, um parâmetro só, pelo índice
  `user_id, portfolio_id, ticker`) e um único `build_portfolio` por operação, em vez de
  uma leitura e um `build_portfolio` por ativo.
- O extrato de Movimentação confere os candidatos (`apply_candidates`) só contra o ledger
  salvo dos ativos deles; depois confere os que entraram. Antes eram o ledger inteiro mais
  a conferência.
- Mesmo comportamento: a leitura vem na ordem do ledger inteiro, então o erro (tipo e
  mensagem) é o mesmo; os outros ativos já fechavam, porque toda escrita passa pela mesma
  conferência. Testes: `tests/application/test_revalidate.py` (sem banco) e, com banco,
  `test_ledger_of_tickers.py` (duas consultas) e `test_ledger_touched_writes.py` (nenhuma
  chamada a `list_ledger` nas escritas, as mesmas recusas).
- Sem `EXPLAIN` local (Docker desligado); o índice por ticker já existe em `trades`.
  `corporate_events` filtra pelo índice `user_id, portfolio_id, event_date` (tabela pequena).

### Memoizar as rotas de leitura pela versão do ledger (não feito, por quê)

Avaliado e não implementado, por não ser seguro hoje:

- **Não há versão do ledger.** Edições no lugar (`edit_trade`, `retime_trade`, custo do
  evento, nota de corretagem, troca de código) não mudam contagem nem `created_at`; uma
  versão confiável pede uma coluna nova incrementada em toda escrita (migração e disciplina
  em todos os caminhos). Um caminho esquecido serviria número velho sem aviso.
- **O resultado não depende só do ledger.** Histórico, retorno e número mágico usam
  cotações, câmbio, CDI, proventos, metas e a data de hoje; proventos automáticos mudam
  sem escrita da pessoa. A chave teria de incluir tudo isso.
- **Vários processos.** Cache em memória não vê a escrita feita em outro worker; cache
  compartilhado (banco ou Redis) é infraestrutura nova.
- **Isolamento e PII.** Um cache de resultados financeiros por pessoa e carteira em memória
  é mais um lugar onde um erro de chave mostra dado alheio.

Caminho mais seguro, se a lentidão aparecer: medir as rotas com volume sintético e
guardar a posição por mês (reconstruível do ledger), como a sugestão original.

### Cache da apuração por mês fechado (não feito, por quê)

Avaliado em 09/12/2026 e não implementado: a invalidação não cobre com segurança toda
escrita que muda um mês já fechado.

- **"Mês fechado" não é imutável.** Qualquer escrita com data anterior muda o preço médio
  e, com ele, o resultado de todos os meses seguintes: importação de extrato antigo
  (`add_import`/`add_trades`), lançamento manual (`add_trade`), edição e troca
  (`edit_trade`, `replace_trade`, `retime_trade`, que muda o mês do pregão), exclusão
  (`delete_trade`, `delete_import`), eventos corporativos (`add_events`, custo da
  bonificação informado depois), nota de corretagem (custos rateados e IRRF da nota em
  `brokerage_note_fees`, apagados com a nota) e troca de código (`save`/`delete` dos
  apelidos e `merge_settings`, que reescrevem o ticker do histórico).
- **Não depende só do ledger.** A classe de cada ativo (`set_class`) decide se a venda é
  ação, ETF, BDR, FII ou fica fora; o prejuízo inicial (`set_opening_losses`) muda todos
  os meses; o day trade (PR #208) casa compras e vendas do dia inteiro, então um
  lançamento novo no mesmo dia muda o mês. As regras são por vigência e o código pode
  mudar uma regra antiga.
- **Sem versão do ledger.** Como na seção anterior: edições no lugar não mudam contagem
  nem `created_at`. Invalidar "a partir do mês da escrita" pede passar o mês de cada uma
  dessas escritas para o cache, em cada caminho; um esquecido serviria um DARF velho sem
  aviso, que é o pior erro possível nesta tela.
- **Vários processos e isolamento:** os mesmos motivos da seção anterior.

Se a apuração ficar lenta: medir com volume sintético e, primeiro, ler menos (só as
colunas usadas, sem montar `TradeRow` inteiro). Um cache só faria sentido com uma coluna
de versão por pessoa incrementada por gatilho no banco (em `trades`, `corporate_events`,
`brokerage_note_fees`, `ticker_aliases`, classes e prejuízo inicial), que não depende
de disciplina em cada caminho do código.

## UX e UI

| Gravidade | Achado                                                                                                                        | Sugestão                                                                                       |
| --------- | ----------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Alta      | Finanças fora da barra de baixo do celular                                                                                    | Trocar Proventos por Finanças ou destacar em Mais                                              |
| Alta      | `window.confirm` nativo para excluir e substituir (6 lugares)                                                                 | `ConfirmDialog` sobre o `Modal`; ou desfazer por 5 s                                           |
| Média     | Texto de 11 px em eixos e rótulos; abas que rolam sem indício e com `aria-pressed` em vez de `tablist`                        | Mínimo de 12 px; gradiente na borda; semântica de abas (feito em 07/12: `feat/ux-a11y-polish`) |
| Média     | "Importar da B3", "Importar investimentos" e "Extrato do banco" parecem iguais; Metas por ativo e Objetivos com o mesmo ícone | Nomes e ícones distintos (feito em 07/12: `feat/ux-a11y-polish`)                               |
| Baixa     | Abertura de Finanças com jargão (OFX); rótulo do olho com leitura dupla                                                       | Frase com a ação primeiro (feito em 07/12: `feat/ux-a11y-polish`)                              |

## Testes

| Gravidade | Lacuna                                                                                                                                                                                  |
| --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Alta      | ~~Fuso: `today` às 22h em São Paulo (virada de dia em UTC) sem teste em `tests/api`~~ feito                                                                                             |
| Alta      | Web só tem teste de `lib/`; nenhum teste de tela nem e2e (Playwright: login, importar, carteira, DARF)                                                                                  |
| Média     | Isolamento de mercado, 2FA e eventos corporativos; importar o mesmo OFX duas vezes e em duas carteiras; ~~virada de ano com prejuízo a compensar e venda no limite da isenção~~ (feito) |
| Baixa     | ~~Testes com `datetime.now` real perto do limite do TOTP; tabela de entradas de `forms.ts`/`decimal.ts`~~ (feito); cartão em 29/02 e OFX vazio ou truncado                              |

## Produto (lacunas novas)

| Prioridade | Ideia                                                               | Dono?                   |
| ---------- | ------------------------------------------------------------------- | ----------------------- |
| 1          | Selo de dados velhos (cotação, saldo manual, câmbio) na Visão geral | não                     |
| 2          | Reserva em meses com cenário "sem renda"                            | sim (item 15)           |
| 3          | Concentração por emissor, país e moeda                              | limites são seus        |
| 4          | ~~Revisão anual de premissas (metas, simulador)~~ feito             | não                     |
| 5          | Calendário anual de decisões fiscais e de aporte                    | prazos só com fonte     |
| 6          | Ficha do "plano B" da família, sem senhas                           | decidir o que cadastrar |
| 7          | Escada de liquidez (precisa de prazo de resgate por investimento)   | sim                     |
| 8          | Rentabilidade líquida de IR em renda fixa; custos e taxas por ano   | regra fiscal com fonte  |
| 9          | Apólices, dívidas e financiamentos, previdência e FGTS              | dados e regras do dono  |

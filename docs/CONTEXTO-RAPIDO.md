# Contexto rápido

Leia só isto para começar uma tarefa. O detalhe fica nos links; abra apenas o da área em que vai mexer. Conferido em 2026-12-25.

## O que é

Carteira pessoal e da família: investimentos, proventos, imposto e finanças do dia a dia. Cada pessoa vê só o que é dela. Roda no computador do dono; ainda não há endereço público.

## Onde está cada coisa

| Preciso de                          | Abro                                                  |
| ----------------------------------- | ----------------------------------------------------- |
| O que falta e a ordem               | [roadmap.md](roadmap.md)                              |
| O que só o dono resolve             | [pendências](plans/2026-12-07-pendencias.md)          |
| Como um fluxo funciona              | [fluxos/](fluxos/README.md), um arquivo por área      |
| Quais arquivos mudar em cada função | skill `project-map`                                   |
| Para que serve um arquivo           | o README da pasta dele                                |
| Tabelas e colunas                   | [modelo-de-dados.md](architecture/modelo-de-dados.md) |
| Por que foi feito assim             | [adr/](adr/README.md)                                 |
| Regra de imposto                    | [fiscal/](fiscal/README.md)                           |

## Como as partes conversam

1. O que a pessoa importa ou digita vira lançamento no **ledger**, que é a única fonte da verdade.
2. Posição, preço médio, imposto e patrimônio são **recalculados a cada leitura**; nada disso fica gravado.
3. A web só fala com a API por `apps/web/src/lib/api.ts`, e a API filtra tudo pelo `user_id` da sessão.
4. Dinheiro sai da API como texto decimal ("1234.50"). Na tela, `lib/format.ts` mostra e `components/number-input.tsx` recebe.

## Regras que mais pegam

- Dinheiro nunca é `float`. Campo de dinheiro usa `MoneyInput`, `PriceInput`, `QuantityInput` ou `PercentInput`; um teste barra os outros.
- Rota nova tem teste de isolamento: recurso de outra pessoa responde 404.
- Rota que altera dados exige o cabeçalho `x-carteira-client`; um teste percorre todas.
- Tabela ou coluna nova entra na migração, no modelo de dados, na exportação e no apagar conta.
- Aviso novo da Visão geral vai dentro de `PendingLine`; caixinha de gráfico é a `ChartTip`.
- Bloco que carrega guarda a altura (`Pulse` ou `Skeleton`), para a tela não pular.
- Arquivo novo é citado no README da pasta; `scripts/check_docs.py` confere.

## Ver as telas sem dados reais

Com o ambiente da skill `qa-browser` de pé:

```bash
python .claude/skills/qa-browser/scripts/screens.py PASTA --only carteira,metas
```

Fotografa as telas em 1366 e 390 px com a pessoa de demonstração e mede tempo, salto ao carregar (CLS), altura, acessibilidade e erros. O resumo sai em `PASTA/resumo.md`. Sem `--only`, faz todas em cerca de 40 segundos.

## Conferir antes do PR

| O que mudou | Rodar                                                                                                |
| ----------- | ---------------------------------------------------------------------------------------------------- |
| Web         | em `apps/web`: `npx tsc --noEmit`, `npx eslint src`, `npx vitest run`                                |
| API         | `uv run ruff check .`, `uv run mypy` e os testes da área; a CI roda a suíte inteira em quatro partes |
| Tela        | `screens.py` antes e depois, nas duas larguras                                                       |
| Documento   | `uv run python scripts/check_docs.py`                                                                |

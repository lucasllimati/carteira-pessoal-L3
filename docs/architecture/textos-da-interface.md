# Textos da interface

Glossário de UI da web (revisão geral de 2026-12-14). Vale para rótulos, mensagens, avisos e botões. Os nomes das **métricas** (resultado, lucro, ganho, rentabilidade, patrimônio) ficam em [../domain/glossario.md](../domain/glossario.md#métricas-um-nome-por-conta).

## Plural

- Nunca "lançamento(s)", "novo(s)" ou "item(ns)". Use `count` e `pick` de `apps/web/src/lib/plural.ts`:
  - `count(n, "lançamento")` dá "1 lançamento" ou "3 lançamentos";
  - para o plural irregular, passe a forma: `count(n, "ação", "ações")`;
  - `pick(n, "mudou", "mudaram")` concorda o verbo ou o adjetivo.
- O zero vai no plural: "0 lançamentos".
- Verbo e adjetivo concordam com o número: "1 lançamento mudou", "3 lançamentos mudaram".

## Palavras

| Use                    | Para                                                                                                                                    | Não use                                                                  |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Lançamento             | Qualquer linha da carteira: compra, venda, evento ou provento. A tela se chama Lançamentos                                              | "negociação" para uma compra ou venda                                    |
| Compra / venda         | Quando o lado importa ("Informe a data da compra ou venda")                                                                             | "operação", "trade"                                                      |
| Negociação da B3       | Só o nome do relatório (Excel de Negociação da Área do Investidor)                                                                      | —                                                                        |
| Movimentação da B3     | Só o nome do extrato (Excel de Movimentação)                                                                                            | —                                                                        |
| Negócio                | Uma linha da nota de corretagem                                                                                                         | —                                                                        |
| Valor aplicado (custo) | O que você pagou pelo que ainda tem, com as taxas; o mesmo nome em Visão geral, Posições, Análise, Ativo, Resultado, Cadastro e Família | "Investido", "Custo na bolsa", "Custo da carteira", "Aplicado em ativos" |
| Investido hoje         | O valor de hoje da carteira (bolsa pela cotação, mais os investimentos por valor, sem a reserva)                                        | usar para o custo                                                        |
| Provento               | Dividendo, JCP e rendimento juntos; o tipo só quando importa                                                                            | "dividendo" para todos                                                   |
| Cotações               | O preço de mercado buscado com o opt-in                                                                                                 | "preços em tempo real"                                                   |

## Frases

- Uma ideia por frase. Subtítulo de tela em uma linha: o que a tela responde, não como funciona.
- Botão diz o que acontece: "Importar 3 lançamentos", não "Enviar".
- Aviso diz o que fazer: "Importe o Excel de Negociação para usar a data do pregão."
- Erro não pede desculpas e não esconde o motivo.

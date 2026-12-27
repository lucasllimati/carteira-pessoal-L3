# Telas e fluxos: revisão e novas ideias (2026-12-27)

Pedido do dono em 2026-12-27: revisar funções, gráficos, comparativos, fluxos e aparência ("linhas quebradas, tendo espaço, fica feio"), com mais automação. Revisão feita nas fotos e medidas de todas as telas em 1366 e 390 px, com a carteira de demonstração.

## Corrigido

| Onde                                                     | O que era                                           | Agora                                                             |
| -------------------------------------------------------- | --------------------------------------------------- | ----------------------------------------------------------------- |
| Textos de todas as telas                                 | Quebravam na metade do cartão                       | Usam a largura toda, e a última linha não fica com uma palavra só |
| Números acima dos gráficos, Patrimônio e Finanças        | Coluna vazia à direita, com o rótulo em duas linhas | As colunas ocupam a linha toda                                    |
| Códigos dos ativos, "DARF de 04/2024", títulos de tabela | Partidos em duas linhas                             | Inteiros                                                          |
| De onde resgatar primeiro                                | "pelo taxa combinada"                               | "pela taxa combinada"                                             |

O `screens.py` passou a apontar texto quebrado com espaço livre, coluna vazia e rótulo em duas linhas. No celular, rótulo longo em duas linhas é normal.

## Automações novas

| #   | O que faz                                                                                                                          | Regra                                                                   |
| --- | ---------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| M1  | **Atualizar os saldos**: em Renda fixa, o app preenche os saldos parados com a cota da CVM, o preço do Tesouro ou a taxa combinada | O publicado vem marcado; a estimativa, não. Nada é gravado sem "Salvar" |
| M2  | **Contas fixas de uma vez**: Finanças → Previsão cria todas as que já têm conta e categoria                                        | Os nomes aparecem antes do clique                                       |
| M3  | **Finanças em Pendências**: lançamentos a resolver, contas do mês e gastos que se repetem                                          | Cada linha abre o lugar certo                                           |
| M4  | **Investimento vencido**: Pendências pede para registrar o resgate                                                                 | Só lembra                                                               |

## Ideias para escolher

**Esforço:** P (até meio dia), M (um PR). Nenhuma está feita.

| #   | Ideia                               | O que resolve                                                                                | Esf. |
| --- | ----------------------------------- | -------------------------------------------------------------------------------------------- | ---- |
| N1  | **O salário caiu**                  | Ao entrar a renda do mês, mostrar o aporte planejado e o que comprar                         | M    |
| N2  | **Número de pendências no menu**    | Saber que há algo a fazer sem abrir a tela                                                   | P    |
| N3  | **Conta fixa que não veio**         | Avisar quando a conta de sempre passa do dia e não aparece no extrato                        | P    |
| N4  | **Para onde vai o que venceu**      | Quando um CDB vence, comparar deixar na reserva, reaplicar ou cobrir a classe abaixo da meta | M    |
| N5  | **Resgate registrado pelo extrato** | Ligar o crédito no banco ao investimento vencido e encerrar com um clique                    | M    |
| N6  | **Resumo do mês pronto no dia 1º**  | Fechamento com o que falta conferir, em uma lista só                                         | M    |

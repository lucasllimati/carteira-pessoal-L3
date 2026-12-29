# Aperto, dívidas e diário de decisões

- **Status:** feito
- **Data:** 2026-12-29

O dono trouxe um modelo de planejador financeiro completo e pediu para rever tudo e implementar o que faltasse. A maior parte já existia. Este plano registra a comparação, as regras do que entrou e o que ficou de fora.

## O que o modelo pede e onde está

| Pedido                                   | No app                                                                       |
| ---------------------------------------- | ---------------------------------------------------------------------------- |
| Fluxo de caixa e orçamento, Sankey       | Já existia: Finanças → Resumo (O caminho do dinheiro) e Orçamento            |
| Patrimônio por liquidez                  | **Novo:** Patrimônio → Quanto dá para usar, e quando                         |
| Meses de fôlego (runway) e estresse      | **Novo:** Patrimônio → Teste de aperto                                       |
| Rebalanceamento por faixas               | Já existia: Posições, Oportunidades e o lembrete de rebalancear              |
| Tese por ativo, gatilho de saída, diário | **Novo:** Diário de decisões ([ADR 0059](../adr/0059-diario-de-decisoes.md)) |
| Proteção contra impulso (quarentena)     | **Novo:** a espera de 1, 7 ou 30 dias do diário                              |
| Avalanche × bola de neve                 | **Novo:** Dívidas → Qual dívida pagar primeiro?                              |
| Quitar ou investir                       | Já existia: Dívidas → Vale adiantar?                                         |
| Impostos                                 | Já existia: Imposto                                                          |
| Nota de saúde de 0 a 100                 | Já existia: Patrimônio                                                       |
| Quedas (underwater)                      | **Novo:** Análise → Risco, dia a dia e contra o Ibovespa                     |
| Cenários com faixas de chance            | Já existia: Simulador                                                        |
| Gamificação do processo                  | Desafios do mês, e **novo:** decisões revistas e esperas cumpridas           |

## Regras do que entrou

**Prazo do dinheiro.** Não há norma para essas faixas; são nossas.

- **Hoje:** contas, reserva que não vence depois, caixinhas e saldo em conta.
- **Poucos dias:** bolsa, exterior (pela PTAX), Tesouro, cripto e o que já venceu.
- **Prazo não informado:** renda fixa e fundos sem vencimento no cadastro.
- **Só no vencimento:** o resto. Faturas de cartão descontam do que dá para usar.

**Teste de aperto.** `falta = gastos × (1 + alta) − renda × (1 − queda)`, pelas médias dos meses fechados. O que falta sai primeiro do dinheiro de hoje e depois da bolsa já com a queda. `meses = (hoje + poucos dias) ÷ falta`. Prazo não informado e travado não entram.

**Ordem das dívidas.** Mês a mês, em centavos, do saldo de hoje. As parcelas seguem; a sobra e a parcela de quem terminou vão para a primeira da fila (maior juro ou menor saldo). Seguro e tarifa ficam fora. Se alguma parcela não vence os juros, avisa em vez de calcular.

**Diário.** Espera de 1, 7 ou 30 dias; revisão seis meses depois. Migração 0109 em `purchase_reasons`.

## Rotina sugerida

- **Todo mês:** Pendências → Fechamento do mês → "Bate com o banco?" → Aporte do mês.
- **Todo trimestre:** Revisão do trimestre → Teste de aperto → Diário, em "Para rever agora".

## Pontos cegos e melhorias

1. **Prazo sem cadastro.** Renda fixa sem vencimento fica em "prazo não informado", e o patrimônio disponível sai menor do que é. Melhoria: ler liquidez e vencimento do banco ligado.
2. **Imposto na hora de vender.** O teste de aperto usa o valor cheio da bolsa. Melhoria: descontar o imposto estimado das posições no lucro.
3. **Revisar pelo preço.** É fácil chamar de boa a decisão que deu lucro por sorte. A tela pede para julgar pelo que se sabia no dia. Melhoria: mostrar o motivo antes do resultado do ativo.

## Fora desta entrega

- Nota de saúde ao longo do tempo: precisa guardar a nota todo mês.
- Correlação entre os ativos: com poucos meses de histórico o número engana.
- Esconder preços em queda: o app não tira da pessoa um dado dela.

## Fontes

- Juros mais altos primeiro × menor primeiro: [Nubank](https://blog.nubank.com.br/metodo-avalanche-e-bola-de-neve/).
- Reserva de 3 a 6 meses: [Fidelity](https://www.fidelity.com/learning-center/personal-finance/financial-health-test).
- Espera e motivo escrito são prática recomendada, com pouca pesquisa direta: [CMC Markets](https://www.cmcmarkets.com/en-gb/investing-guides/avoiding-emotional-decisions).

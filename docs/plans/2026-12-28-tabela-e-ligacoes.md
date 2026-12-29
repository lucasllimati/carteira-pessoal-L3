# Tabela de lançamentos e as próximas melhorias (2026-12-28)

Pedido do dono em 2026-12-28: revisar os fluxos, listar o que falta e deixar Conciliar e Lançamentos mais completos, com uma tabela para ver e marcar (data, valor, vínculo, descrição, categoria, total e terceiros). Aprovado no mesmo dia ("implemente tudo"), com todas as colunas possíveis, que ele liga, desliga e ordena.

## Abordagens

| Opção                                        | Por que sim ou não                                                                      |
| -------------------------------------------- | --------------------------------------------------------------------------------------- |
| **Lista e Tabela, com um botão** (escolhida) | A lista continua melhor no celular; a tabela serve para comparar e marcar no computador |
| Só a tabela                                  | As colunas não cabem no celular                                                         |
| Editar tudo na célula, como no Excel         | Valor, data e conta vêm do banco: mudar sem querer estragaria o saldo                   |

## Entregas, na ordem

| #   | O que                                                                                                                                                                                   | Situação |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
| 1   | Tabela com 24 colunas, seleção com soma, "Ligar", mais filtros e CSV igual à tela                                                                                                       | Feita    |
| 1   | Desfazer a última mudança (item 1) e teclas para resolver (item 16)                                                                                                                     | Feita    |
| 2   | Extrato por pessoa com PDF (3), divisão padrão (4), limite do cartão com parcelas (7, já existia), estorno ligado à compra (8), total da fatura contra a soma do app (9)                | Feita    |
| 3   | Ligar ao banco: provento (10), aporte (11) e DARF pago (13)                                                                                                                             | Feita    |
| 4   | Repetidos que já entraram (2), viagem ou projeto (5), IOF junto da compra no exterior (6), posição contra a B3 (12), pasta do IRPF (14), busca única (15), histórico do lançamento (17) | A fazer  |

Antes de cada item, conferir no código se uma parte já existe. A pasta do IRPF (14) só junta comprovantes: dizer o que é dedutível exige fonte legal e caso documentado.

## Regras da tabela

- Valor, data e conta não mudam na linha: para isso, abrir o lançamento.
- "Minha parte" e "Terceiros" seguem o gasto dividido e as devoluções; transferência não tem nenhum dos dois. Na soma dos marcados, os dois são só dos gastos.
- Desfazer volta nome, categoria, subcategoria, etiquetas, fixo e conferido. Ligação e "de quem é" se desfazem no lançamento.
- As colunas ficam no navegador da pessoa, sem nenhum dado dos lançamentos.

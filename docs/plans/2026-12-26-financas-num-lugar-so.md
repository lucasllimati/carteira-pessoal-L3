# Finanças num lugar só (2026-12-26)

Pedido do dono, aprovado por ele em 2026-12-26 ("pode implementar tudo"): resolver tudo no próprio lançamento, ligar vários a um só, ter o saldo certo, fechar o mês, não pagar pelos outros por esquecimento e ter menos trabalho manual. A UX de todas as telas de Finanças é revista junto.

## Por quê

A conta do dono está zerada no banco e positiva no app. Conciliar não muda o saldo (saldo inicial mais lançamentos), então faltava um caminho para achar a diferença. O resto é trabalho manual espalhado em abas.

## Decisões

- **O app faz sozinho** só o que é certo: a categoria que a pessoa sempre usa naquele lugar, com a marca "automático" e desfazer.
- **Esperam o OK da pessoa:** ligar lançamentos, criar ajuste de saldo e fechar o mês.
- **Previsão de falta de dinheiro** nunca conta com o que os outros devem.
- **Fora:** Open Finance (dado a terceiro e custo; decidir à parte) e IA de fora.

## Abordagens consideradas para o saldo

| Abordagem                                                   | Por que sim ou não                                                              |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Editar o saldo inicial até bater                            | Já dá para fazer; esconde lançamento que falta. Não                             |
| Só um ajuste automático                                     | Rápido, mas o erro volta no mês seguinte sem explicação. Só como último recurso |
| **Conferir contra o banco, apontar a causa e fechar o mês** | Escolhida: o erro novo só pode estar depois do último mês conferido             |

## Etapas (um PR cada)

- [x] **1. Conferir saldo e fechar o mês.** Aba Saldo: saldo dia a dia com o que entrou e saiu, saldo do banco informado, diferença com as causas prováveis, ajuste e fechamento. [ADR 0041](../adr/0041-conferir-saldo-e-fechar-o-mes.md).
- [x] **2. Cobranças e falta de dinheiro.** Quem, quanto e quando já ao dividir; aviso toda semana até receber, adiar ou desistir; valor e nome no aviso só com opção ligada em Conta; sugestão de ligar o Pix de quem deve; quadro "Você está pagando pelos outros"; aviso do dia em que falta dinheiro e o que resolveria.
- [x] **3. Tela completa de lançamento.** Criar, editar e conciliar no mesmo lugar; várias ligações com valor em cada; parcelado, todo mês e gasto fixo; uma compra em várias categorias; divisão por pessoa (igual, por % ou por valor). No lançamento do banco, data, valor e conta não mudam. [ADR 0043](../adr/0043-lancamento-por-inteiro.md).
- [x] **4. Lista única.** Conciliar vira o filtro "Para resolver" de Lançamentos, com fila de revisão e edição de vários de uma vez.
- [x] **5. Regras e sugestões que aprendem.** Regra também põe nome e etiqueta e marca como conferido; somas sugeridas (dois Pix que fecham uma conta). Também: colar a tabela de regras, importar a planilha própria e corrigir a regra que ficou velha. [ADR 0044](../adr/0044-regras-que-aprendem.md).
- [x] **6. Gráficos e o resto.** Caminho do dinheiro, assinaturas com custo por ano, orçamento que passa a sobra e sugere remanejar, próximas faturas, gasto acumulado contra o normal, clicar no gráfico abre os lançamentos; Resumo com menos blocos (calendário, mês a mês e guardado foram para Tendências). [ADR 0045](../adr/0045-orcamento-que-passa-a-sobra.md).

## O que vem da planilha do dono

Ele controla os cartões numa planilha própria e pediu para trazer o que fizer sentido (2026-12-26). Só a estrutura entra aqui; nenhum dado dela vai para o repositório.

| Na planilha                                 | No app                                                                                                                | Etapa |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | ----- |
| Subcategoria                                | Segundo nível, opcional, dentro da categoria; totais e gráficos abrem por ela                                         | 3     |
| Loja / Plataforma                           | Nome limpo da loja, reconhecido por palavra ("DL*GOOGLE" vira Google Play), separado do nome da compra                | 3     |
| Natureza                                    | Essencial, estilo de vida, desenvolvimento, doações, tarifas, a receber: vem da categoria e a subcategoria pode mudar | 3     |
| Cobrança fixa                               | A marca "é um gasto fixo"; o padrão vem da subcategoria                                                               | 3     |
| Parcela, total de parcelas, valor da compra | Parcela 5 de 10, com o total da compra                                                                                | 3     |
| Mês da fatura                               | Já sai do fechamento do cartão; mostrar no lançamento                                                                 | 3     |
| Palavra-chave → categoria e subcategoria    | Regras; **colar a tabela** da planilha cria todas de uma vez, com prévia                                              | 5     |
| Motor: sugerida x escolhida                 | Mostrar quando a escolha da pessoa difere da regra e oferecer corrigir a regra                                        | 5     |
| Histórico das compras                       | Importar a planilha com categoria, subcategoria, loja e parcela, com prévia e sem duplicar                            | 5     |
| Resumo por natureza                         | Quanto do mês é essencial e quanto é escolha                                                                          | 6     |

Referências olhadas: Monarch, Copilot, YNAB, Splitwise, Mobills, Organizze e Firefly III.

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

## Fluxos inteligentes

O dono pediu as seis em 2026-12-27. Todas feitas. Nada é gravado sem o clique da pessoa.

| #   | Ideia                               | Como ficou                                                                                                                                               |
| --- | ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | **O salário caiu**                  | Na Visão geral, quando a renda do mês passa de metade da média e falta o aporte combinado: quanto falta, o que comprar e aviso se o saldo previsto acaba |
| N2  | **Número de pendências no menu**    | Selo em Pendências e em Mais, com a mesma conta da tela                                                                                                  |
| N3  | **Conta fixa que não veio**         | Três dias depois do previsto, só se o extrato da conta já passou desse dia. Em Pendências, em Finanças e no celular (sem o nome)                         |
| N4  | **Para onde vai o que venceu**      | Em Renda fixa, por 30 dias depois do vencimento: reserva, dívida cara, objetivos, classes abaixo da meta e o comparador                                  |
| N5  | **Resgate registrado pelo extrato** | O app acha a entrada parecida perto do vencimento; "É este, encerrar" registra o valor recebido, encerra e tira a entrada da renda                       |
| N6  | **Resumo do mês pronto no dia 1º**  | No topo do Fechamento, o que falta conferir: extratos, lançamentos, categorias, contas fixas, saldos, extrato da B3 e proventos estimados                |

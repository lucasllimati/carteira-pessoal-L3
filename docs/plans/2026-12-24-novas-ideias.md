# Novas ideias e prioridades (2026-12-24)

Pedido do dono em 2026-12-24: atualizar as sugestões e listar funcionalidades novas para finanças, controle financeiro, análise de dados, gastos e investimentos. Feito só com leitura do código e dos docs (nada foi executado).

Não repete as ideias de [2026-12-05-ideas-and-competitors.md](2026-12-05-ideas-and-competitors.md) nem da seção 1.7 de [2026-12-23-revisao-geral.md](2026-12-23-revisao-geral.md) (XIRR, risco e drawdown, "e se fosse no CDI", P/VP dos FIIs, alerta de corte de provento, cascata do mês, mapa de cobertura dos extratos, central de metas e outras). Antes de entrar aqui, cada ideia foi procurada no código: previdência (PGBL/VGBL), dívidas e financiamentos, Monte Carlo, XIRR e cashback não existem hoje.

**Esforço:** P (até meio dia), M (um PR), G (vários PRs ou decisão de modelo). **Depende:** o que precisa existir antes (fonte legal, decisão do dono, opt-in).

## 1. Prioridades atualizadas

O que já saiu da revisão de 2026-12-23 (PRs #498 a #510): E1 (`error.tsx` e `global-error.tsx`), E4a (abrir com os valores ocultos e sair por inatividade), E5, E6 (o aviso de backup sem o comando do administrador), E7, E8, E9, E10, D6, B4 (exportação pede a senha), R1 (limitador pelo `client_ip`), R4 e R12.

Ordem sugerida para o que falta, sem depender do dono:

| #   | O quê                                                                                                                                                                                                                                   | Por quê                                                                             |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| 1   | D1 a D4 da revisão: média de proventos pelos meses com histórico (hoje divide por 12, `domain/income.py`), estimado separado do recebido, estorno sem categoria fora da receita e saldo projetado do mês corrente sem contar duas vezes | São números que o dono confere de cabeça; um erro neles tira a confiança no resto   |
| 2   | D5, D7 e D8: uma base para os pesos, uma regra para "exterior" e um "aporte do mês"                                                                                                                                                     | As telas se contradizem                                                             |
| 3   | B1: modo de produção (runbook, `APP_ENV=prod`, `next build`/`next start`, uvicorn sem `--reload`)                                                                                                                                       | Hoje só existe o modo de desenvolvimento; sem isso não dá para abrir para a família |
| 4   | E4b/R3: sessão com renovação e "Aparelhos conectados"                                                                                                                                                                                   | A sessão dura 30 dias fixos (`application/auth.py`)                                 |
| 5   | P2: importar a partir de uma data                                                                                                                                                                                                       | Pedido do dono                                                                      |
| 6   | As ideias do grupo A abaixo                                                                                                                                                                                                             | Usam o motor fiscal e de posição que já existe, que é o diferencial do app          |

## 2. Ideias novas

### A. Investimentos e imposto (usam o motor que já existe)

| #   | Ideia                                                     | O que mostra                                                                                                                                           | Esf. | Depende                                                           |
| --- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ---- | ----------------------------------------------------------------- |
| A1  | **Simular uma venda antes de vender**                     | "Se eu vender 100 de X hoje": resultado, IR do mês, se passa dos R$ 20 mil isentos, DARF previsto, prejuízo que será usado e o peso da carteira depois | M    | Só o motor de apuração; texto "confira com um contador"           |
| A2  | **Quanto ainda cabe na isenção do mês**                   | Barra "vendeu R$ X de R$ 20 mil em ações neste mês" e quanto falta, com o lembrete de que FII, ETF e day trade não entram na isenção                   | P    | A regra já está documentada (ADR 0007)                            |
| A3  | **Prejuízo que pode ser usado**                           | Lista de posições com resultado negativo ao lado do prejuízo a compensar e o efeito no IR se realizado. Só informa, sem dizer "venda"                  | M    | Revisão do `tax-validator`; aviso de que não é recomendação       |
| A4  | **Quanto custa a carteira por ano**                       | Corretagem e emolumentos das notas, taxa de administração de ETFs e fundos (informada pelo usuário), custódia e IOF, em reais e em % do patrimônio     | M    | Campo de taxa de administração no Cadastro                        |
| A5  | **"E se eu não tivesse vendido?"**                        | Para cada venda, o valor de hoje das cotas vendidas (com os proventos perdidos) contra o que foi feito com o dinheiro                                  | P/M  | Cotações históricas que já existem                                |
| A6  | **Escada de vencimentos da renda fixa**                   | Barras por mês ou ano de quanto vence, por indexador, e o que fica parado sem destino                                                                  | P    | Vencimentos já cadastrados                                        |
| A7  | **Comparador de renda fixa líquida**                      | CDB × LCI/LCA × Tesouro com a mesma taxa equivalente líquida (IR regressivo e isenção), pelo prazo escolhido                                           | P    | Regra de IR da renda fixa já existe (ADR 0027)                    |
| A8  | **Previdência privada (PGBL/VGBL)** (feito em 2026-12-27) | Saldo, aportes, regime (progressivo ou regressivo) e quanto do PGBL ainda cabe no limite de dedução do ano                                             | M/G  | Fonte legal com vigência para o limite e as tabelas (`tax-rules`) |
| A9  | **Bola de neve dos proventos**                            | Quanto dos aportes do ano veio de proventos reinvestidos e quanto veio do salário, e a curva ao longo dos anos                                         | P    | Aportes e proventos já existem                                    |
| A10 | **Carteira de referência própria**                        | A pessoa define uma carteira teórica (por exemplo 40% ações, 30% FII, 30% CDI) e compara a rentabilidade dela com a real                               | M    | Índices que já existem                                            |
| A11 | **Lembrete de rebalancear**                               | A cada N meses, ou quando um peso passa X pontos da meta, aviso na Visão geral e na Agenda                                                             | P    | Metas por classe já existem                                       |
| A12 | **Real × projetado na renda fixa** (pedido do dono)       | Quanto cada CDB, Tesouro ou caixinha valeria hoje e no vencimento só pela taxa, desde a compra, num gráfico ao lado dos saldos informados              | P    | Feito: indexador e taxas do Banco Central já existiam (ADR 0020)  |

### B. Controle financeiro e gastos

| #   | Ideia                                         | O que mostra                                                                                                                                              | Esf. | Depende                                                  |
| --- | --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | -------------------------------------------------------- |
| B1  | **Quanto posso gastar por dia**               | Saldo do mês depois das contas fixas, das faturas e do aporte planejado, dividido pelos dias que faltam: "R$ 82 por dia até 31/12"                        | P/M  | Recorrentes e previsão já existem                        |
| B2  | **Dívidas e financiamentos**                  | Empréstimo e financiamento com tabela SAC ou Price, saldo devedor, juros pagos e simulação de "amortizar R$ X agora ou investir"                          | G    | Modelo novo (migração, ADR)                              |
| B3  | **Cofrinho dos gastos do ano**                | IPVA, IPTU, seguro, material escolar e anuidades: quanto guardar por mês para cada um, com o saldo de cada cofrinho                                       | M    | Previsões "a cada N meses" já existem                    |
| B4  | **Aumento de assinatura e cobrança repetida** | Aviso quando um recorrente vem mais caro que a média, quando a mesma cobrança aparece duas vezes no mês e um resumo das tarifas bancárias e do IOF do ano | P/M  | Recorrentes e "Gastos que voltam"                        |
| B5  | **Inflação pessoal**                          | Quanto o gasto subiu por categoria em 12 meses contra o IPCA oficial: "sua inflação foi 7,8%; o IPCA, 4,6%"                                               | M    | IPCA já vem do Banco Central                             |
| B6  | **Estilo de vida que cresce com a renda**     | Gasto contra receita em 12 a 24 meses: se o gasto sobe junto com cada aumento, aparece o aviso                                                            | P    | Resumos mensais já existem                               |
| B7  | **Cashback, pontos e milhas**                 | Saldo e validade por programa, e quanto o cartão devolveu no ano contra a anuidade                                                                        | M    | Lançamento manual (sem integração)                       |
| B8  | **Preço em horas de trabalho**                | Ao lado de um gasto ou categoria, o valor em horas de trabalho pela renda líquida informada                                                               | P    | Opção desligada por padrão                               |
| B9  | **Desafios do mês**                           | "Gastar 20% menos em delivery", com o progresso e o resultado no Fechamento                                                                               | M    | Categorias e orçamento                                   |
| B10 | **Para onde vai o que sobrou**                | Ordem sugerida para o que sobrou no mês: completar a reserva, quitar a dívida mais cara, metas com prazo e depois investir pelo plano de aporte           | M    | Reserva, objetivos e B2; texto de que não é recomendação |

### C. Análise de dados e projeções

| #   | Ideia                                     | O que mostra                                                                                                                                                          | Esf. | Depende                                             |
| --- | ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | --------------------------------------------------- |
| C1  | **Chance de bater a meta (Monte Carlo)**  | Para cada meta e para "viver de renda": a chance de chegar no prazo e uma faixa de 10% a 90%, em vez de um número só                                                  | M    | Simulador que já existe; premissas na revisão anual |
| C2  | **Projeção do patrimônio em faixa**       | Gráfico em leque do patrimônio futuro pelo aporte médio real e por cenários de retorno                                                                                | M    | C1                                                  |
| C3  | **Nota da saúde financeira**              | Nota de 0 a 100 com os critérios abertos (reserva em meses, taxa de poupança, dívida, concentração, cobertura dos gastos pela renda passiva) e o que mais sobe a nota | M    | Indicadores que já existem                          |
| C4  | **Mapa de calor dos gastos**              | Gasto por dia do mês e por dia da semana: o fim de semana e a semana do salário aparecem                                                                              | P    | Lançamentos já existem                              |
| C5  | **Gasto fora do padrão**                  | Lançamento muito acima do normal da categoria ou do estabelecimento, com "está certo" para não avisar de novo                                                         | P/M  | Histórico por categoria                             |
| C6  | **Ano contra ano**                        | Mesmo mês ou mesmo período do ano passado, por categoria, por fonte de receita e pelos proventos                                                                      | P    | Retrospectiva anual que já existe                   |
| C7  | **Pergunta livre sobre os dados, sem IA** | Filtros combináveis e salvos ("gastos com saúde em 2026 por pessoa", "proventos de FII por mês") com exportação em CSV                                                | M    | Nada sai do computador                              |

### D. Rotina e organização

| #   | Ideia                                                           | O que mostra                                                                                                                              | Esf. | Depende                                         |
| --- | --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ---- | ----------------------------------------------- |
| D1  | **Calendário fiscal e financeiro do ano** (feito em 2026-12-27) | Prazo do IRPF, informes de rendimentos, DARF de janeiro, IPVA, IPTU e a revisão anual das premissas, na Agenda e no arquivo de calendário | P    | Datas oficiais com fonte, conferidas a cada ano |
| D2  | **Lista para o IRPF**                                           | O que já está pronto (Bens e Direitos, rendimentos, DARF) e o que falta (informes, recibos, exterior), com o pacote do contador ao final  | P/M  | Telas do IRPF que já existem                    |
| D3  | **Relatório do mês para a família** (feito em 2026-12-27)       | Uma página de leitura com patrimônio, metas, proventos e gastos do mês, para mostrar a quem só vê (ADR 0018)                              | M    | Visão da família                                |
| D4  | **Revisão do trimestre**                                        | Ritual guiado: rentabilidade contra os índices, metas, rebalanceamento, orçamento e o que mudar                                           | M    | Fechamento do mês                               |

## 3. Cuidados para todas

- Qualquer número de imposto (A1, A2, A3, A7, A8, D1) segue a regra fiscal do projeto: fonte legal, vigência, caso em `docs/fiscal/casos/` e o aviso "Confira com um contador; regras podem mudar."
- O que sugere uma ação (A3, B10, A11) termina com "Não é recomendação de compra" ou "de venda", como as listas da E7.
- Nada sai do computador sem opt-in; nenhuma das ideias acima precisa de serviço de terceiros.
- Cada ideia que entrar vira um plano próprio por `/new-feature`.

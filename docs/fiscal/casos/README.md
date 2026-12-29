# Casos fiscais

Um arquivo por caso: fonte, vigência, entrada, cálculo e resultado esperado. Cada caso tem um teste `@pytest.mark.fiscal`.

| Arquivo | Caso |
| --- | --- |
| `acoes-001-isencao-vendas-ate-20-mil.md` | Vendas de ações no mês até R$ 20 mil têm o lucro isento |
| `acoes-002-acima-do-limite.md` | Vendas de ações acima de R$ 20 mil pagam 15% menos o IRRF |
| `acoes-003-compensacao-de-prejuizo.md` | Prejuízo de um mês abate o ganho dos meses seguintes |
| `acoes-004-prejuizo-em-mes-isento.md` | Prejuízo de ações em mês isento continua compensável |
| `acoes-005-limite-exato-da-isencao.md` | Vendas de ações que somam exatamente R$ 20 mil no mês são isentas; um centavo acima, não |
| `acoes-006-prejuizo-na-virada-do-ano.md` | Prejuízo de dezembro abate o ganho de janeiro; o IRRF de dezembro, não |
| `acoes-007-simular-venda-que-passa-do-limite.md` | Simular uma venda que faz o mês passar de R$ 20 mil: o lucro das vendas já feitas também paga |
| `acoes-008-vender-no-prejuizo.md` | O que uma venda no prejuízo faz no imposto do mês: abate, fica para depois ou até aumenta |
| `fii-001-aliquota-20-sem-isencao.md` | Lucro com FII paga 20% em qualquer valor |
| `fii-002-prejuizo-so-com-fii.md` | Prejuízo de FII só abate lucro de FII |
| `fii-003-amortizacao-baixa-o-custo.md` | Amortização de fundo: a devolução de capital informada pelo fundo baixa o custo |
| `etf-001-sem-isencao-fora-do-limite.md` | ETF não tem a isenção e não conta no limite das ações |
| `bdr-001-tributado-como-operacao-comum.md` | BDR paga 15% sem a isenção das ações |
| `direitos-001-venda-de-direitos.md` | Venda de direito de subscrição: 15% nas operações comuns, sem isenção e fora do limite das ações; custo zero do recebido |
| `custos-001-rateio-nota.md` | Custos da nota de corretagem repartidos pelo valor de cada operação, fechando no centavo |
| `custos-002-venda-com-custo-incompleto.md` | Venda com parte do custo faltando: a parte que falta conta como zero, e o app avisa antes de pagar ou declarar |
| `darf-001-valor-minimo.md` | DARF abaixo de R$ 10 soma-se ao dos meses seguintes |
| `irrf-001-sobra-no-ano.md` | IRRF que sobra num mês abate os meses seguintes do ano |
| `irrf-002-nao-passa-do-ano.md` | Saldo de IRRF no fim do ano vai para a declaração |
| `irrf-003-dispensa-ate-1-real.md` | Retenção até R$ 1,00 é dispensada |
| `irrf-004-soma-do-mes.md` | A dispensa de R$ 1,00 olha a soma do mês |
| `irpf-001-codigos-bens-e-direitos.md` | Códigos de Bens e Direitos dos ativos de bolsa |
| `irpf-002-situacao-pelo-custo.md` | Situação em 31/12 pelo custo de aquisição |
| `darf-002-vencimento.md` | Vencimento no último dia útil do mês seguinte |
| `irpf-003-codigos-de-rendimentos.md` | Códigos dos rendimentos de bolsa na declaração |
| `darf-003-arredondamento.md` | Arredondamento do lado seguro |
| `etf-002-etf-de-renda-fixa.md` | ETF de renda fixa fica fora do DARF e usa o código 07.08 |
| `irpf-004-comprado-e-vendido-no-ano.md` | Bem comprado e vendido no mesmo ano também se declara |
| `exterior-001-apuracao-anual.md` | Exterior: ano em dólar e em reais, 15%, perda levada adiante e imposto pago lá fora que abate |
| `exterior-002-bens-e-direitos.md` | Exterior em Bens e Direitos: grupo 03, código 01, país e custo em reais pela PTAX de cada compra |
| `exterior-003-compra-e-venda-no-mesmo-dia.md` | Exterior, compra e venda no mesmo dia: a venda sai primeiro do que já havia (decisão do app, dúvida 33) |
| `exterior-004-retencao-nos-eua.md` | Exterior, provento estimado: 30% retidos nos EUA descontados, só na estimativa |
| `irrf-005-so-operacoes-comuns.md` | O IRRF só abate o imposto das operações comuns |
| `jcp-002-ano-do-credito.md` | JCP pelo ano do crédito: a aprovação do anúncio da B3, guardada a cada busca; sem ela, o pagamento |
| `jcp-001-irrf.md` | IR retido no JCP: 15% até 2025, 17,5% desde 2026; na virada, a estimativa usa a maior alíquota entre a da aprovação e a do pagamento |
| `irpf-005-proventos-estimados.md` | Provento estimado do anúncio da B3 fica fora das linhas do IRPF, com o motivo |
| `irpf-006-ficha-por-ativo.md` | Ficha por ativo: CNPJ e razão social do cadastro, proventos do ano nos códigos e histórico de 31/12 por ano |
| `irpf-007-renda-fixa-valor-aplicado.md` | Renda fixa e Tesouro: valor aplicado em 31/12 (custo, sem o rendimento; resgate parcial abate o custo proporcional) |
| `aluguel-001-remuneracao-do-doador.md` | Aluguel de ações: o líquido da remuneração de quem emprestou vai na ficha de tributação exclusiva, sem código sugerido (dúvida 23) |
| `altas-rendas-001.md` | Lei 15.270/2025: retenção de 10% sobre dividendos acima de R$ 50 mil no mês da mesma empresa e aviso de IRPFM acima de R$ 600 mil no ano (só avisos) |
| `rf-001-liquido-estimado.md` | Renda fixa: líquido estimado de um resgate (tabela regressiva por aplicação, IOF antes de 30 dias, LCI/LCA/CRI/CRA/LIG isentos até 2026 e 5% a partir de 2027, Lei 15.588/2026) |
| `rf-002-comparador.md` | Comparador de renda fixa: líquido por opção no mesmo prazo e o CDB equivalente, em % do CDI |
| `rf-003-de-onde-resgatar.md` | De onde resgatar primeiro: fila da menor para a maior mordida de IR e IOF, e quanto tirar de cada um |
| `previdencia-001-limite-do-pgbl.md` | PGBL abate até 12% do rendimento tributável; alíquota da tabela regressiva pelo tempo de cada aporte |
| `datas-001-prazos-do-ano.md` | Informes, declaração e último dia do PGBL, sem inventar período não divulgado |
| `irrf-006-dedo-duro-da-nota.md` | Venda com nota usa o IRRF impresso nela; sem nota, segue estimada |
| `irrf-007-irrf-confirmado-pelo-liquido.md` | O IRRF impresso só vale se o "Líquido para" mostrar que saiu |
| `daytrade-001-aliquota-20-sem-isencao.md` | Day trade paga 20% sem a isenção, menos o IRRF de 1% |
| `daytrade-002-prejuizo-so-com-day-trade.md` | Prejuízo de day trade só abate lucro de day trade |
| `daytrade-003-irrf-do-dia.md` | O IRRF de 1% olha o resultado de cada dia, com as perdas do dia |
| `daytrade-004-limite-dos-20-mil.md` | Venda em day trade conta no limite de R$ 20 mil das ações |
| `daytrade-005-irrf-que-sobra.md` | O IRRF de day trade que sobra abate os meses seguintes do ano |

# apps/web/src/app/financas: Finanças (`/financas`, ADR 0014)

Por pessoa (não pela carteira de investimentos em uso). Contas e categorias são lidas uma vez e passadas às abas; o mês vale para o Resumo e os Lançamentos. Valores respeitam "ocultar valores"; saída e entrada têm sinal e texto para leitor de tela, não só cor.

| Arquivo | Para que serve |
| --- | --- |
| `bill-payments.tsx` | No Resumo, "Fatura contando duas vezes?": o pagamento de fatura que está no gasto e o botão que o liga ao cartão. |
| `bill-payments.test.tsx` | Cartões oferecidos e modo oculto. |
| `page.tsx` | A página: só monta `FinanceView`. |
| `finance-view.tsx` | Dois grupos de abas, **Dia a dia** (Resumo, Lançamentos, Orçamento, Cartões, Previsão, Tendências, com o seletor de mês) e **Configurar** (Contas e categorias, Importar extrato, Regras), ligadas ao painel por `aria-controls`; abaixo de `lg`, a faixa de abas rola de lado e esmaece na borda direita para mostrar que há mais; estados de carregando e erro de contas e categorias. `MonthNav` (seletor de mês) é exportado e reaproveitado no Fechamento do mês. Aba **Orçamento** (F3), com o seletor de mês. Aba **Previsão** (F3b), também com o seletor de mês; mudanças em Finanças avisam o selo do menu (`financeChanged`). Aba **Regras** (F3c), sem o seletor de mês. A aba vem do endereço (`?aba=`). No celular, as abas rolam de lado. `OpenEntries`: um gráfico abre Lançamentos já filtrado; trocar de aba ou de mês esquece o filtro. |
| `first-steps.tsx` | `FirstSteps` (no Resumo: cinco passos em uma linha, `StepsCard`, que abre a lista com o atalho para a aba; some quando tudo foi feito ou em "Não mostrar mais", preferência do navegador, uma por pessoa) e `Glossary` (termos de Finanças, fechado por padrão). Sem o estilo próprio de cartão com borda: cartões, listas e tiles seguem o padrão (`p-5 sm:p-6`, sem borda; tiles `p-4 sm:p-5`), títulos `font-display text-lg`, campos `rounded-xl`. Fatura do cartão com o mesmo sinal do extrato (compra "−", estorno "+" em verde). |
| `summary-tab.tsx` | Resumo do mês, com um gráfico por vez. No topo, a frase do mês (`financeStory`), os números (`MonthNumbers`) e "Falta resolver"; depois os avisos juntos (`Notices`), o seletor do gráfico (Caminho, Cascata, Categorias, Contra o normal e 6 meses), quanto dá para gastar por dia e as contas, fechadas. Só o gráfico aberto carrega. Em Categorias ficam a rosca, os gastos em barras (com subcategorias, horas de trabalho e "Para terceiros" como "Fora do total") e para que servem. |
| `month-insights.tsx` | Lê `/finance/insights` para os gráficos que usam o ritmo, a natureza e as subcategorias; se falhar, eles seguem sem isso. |
| `month-bridge.tsx` | A cascata do mês: do que entrou, menos cada gasto, ao que sobrou ou faltou (`bridgeSteps`). |
| `normal-card.tsx` | Cada categoria contra a média dos meses anteriores: barra é o mês, risco é o normal. |
| `month-charts.test.tsx` | Testes do caminho aberto, da cascata e do contra o normal, com valores ocultos. |
| `notices.tsx` | Os avisos do mês num lugar só, fechados e contados; sem aviso, some. |
| `pace-card.tsx` | Gasto acumulado do mês contra o normal, com a diferença em palavras. |
| `money-path-card.tsx` | O caminho do dinheiro: tocar num nó abre a coluna seguinte (entrada, categoria, subcategoria, lançamento), com o rastro para voltar. No celular, as duas últimas colunas. Oculto, só os nomes. |
| `month-path.tsx` | `MonthPath`: lê as ligações do mês (`GET /finance/funding`), mostra o desenho e a lista, e muda a ordem das rendas. |
| `spending-explorer.tsx` | "Para onde foi cada real": rosca e lista do gasto por categoria, no mês ou em 12 meses; tocar abre as subcategorias e o mês a mês da categoria, e a subcategoria leva aos lançamentos. |
| `spending-explorer.test.tsx` | Todas as categorias, dentro de uma e valores ocultos. |
| `nature-card.tsx` | Quanto do gasto é essencial e quanto é escolha. |
| `payment-ways-card.tsx` | No Resumo: por onde saiu o dinheiro (cada cartão, com à vista e parcelas, Pix, boleto) e o investido. |
| `payment-ways-card.test.tsx` | Forma, banco, parcelas, investido e valores ocultos. |
| `way-entries.tsx` | Os lançamentos de cada forma, para dizer se foi Pix, boleto ou outra: um a um ou todos. |
| `insights.test.tsx` | Testes de marcação dos cartões de gráficos, das próximas faturas, do custo por ano e de remanejar. |
| `daily-allowance.tsx` | "Quanto dá para gastar por dia" no Resumo do mês em curso (ideia B1): `DailyAllowanceCard` lê os recorrentes, a previsão, o plano de aporte e as faturas do mês; `DailyAllowanceView` mostra o valor, até quando vale, o aviso de dinheiro em conta que não cobre o que vence, o que falta cadastrar e "Ver a conta". Sem receita conhecida, não aparece. |
| `daily-allowance.test.tsx` | Testes de marcação: o valor e a conta, último dia, mês sem sobra, o que falta cadastrar, dinheiro curto e valores ocultos. |
| `work-hours.tsx` | `WorkHoursOption` ("Ver em horas de trabalho", em Gastos do mês, desligada por padrão; ideia B8) e `useWorkHours` (as horas por mês, guardadas só no navegador). |
| `work-hours.test.tsx` | Testes de marcação: desligada, ligada com o valor da hora e valores ocultos. |
| `budget-tab.tsx` | Orçamento (F3): totais do mês (orçado, gasto nas orçadas, quantas estouraram), categorias com orçamento das estouradas para as tranquilas (barra com a situação em palavras: dentro, perto do limite, estourou; o que falta ou quanto passou), "Sem orçamento" com o que gastaram, e "Novo orçamento". Ajustar abre o formulário: valor por mês e "Só em <mês>" (exceção), remover ou voltar ao valor de todo mês. Em reais; respeita "ocultar valores". Com os valores ocultos: some a contagem de estouradas, a situação vira "Situação oculta", a lista vai por nome e editar pede para mostrar os valores. O erro do formulário fica ligado ao campo (`aria-invalid`, `role="alert"`). Salvar avisa o selo do menu. No padrão visual (sem borda). No topo, o **mês em três números** (`budget-month-cards.tsx`) e os **grupos pela receita do mês** (`budget-groups.tsx`). |
| `budget-moves.tsx` | "Dá para cobrir o que estourou": passa orçamento de uma categoria para outra, só no mês. |
| `budget-groups.tsx` | Grupos do orçamento por % da receita do mês (estilo AUVP; a aba carrega o mês e passa o recurso, porque a receita também alimenta os cartões do topo): soma das % (avisa quando falta distribuir ou passa de 100%) e gasto fora dos grupos; cada grupo com a meta em reais, o gasto, a barra e a situação em palavras e as categorias; "Novo grupo" e "Ajustar" abrem o formulário (nome, % da receita e as categorias de gasto, com aviso de qual grupo cada uma deixa) e "Apagar grupo" solta as categorias. A pessoa define tudo, sem sugestão. Com os valores ocultos some o real e a situação (a % do plano fica). |
| `budget-groups.test.tsx` | Testes de marcação: resumo do mês, cada grupo com situação e categorias, valores ocultos, sem grupo, sem receita, soma acima de 100% e os formulários (só categorias de gasto e de onde elas saem). |
| `recurring-entries.tsx` | `RecurringEntries`: o cartão "Recorrentes do mês" no topo dos Lançamentos (o que se repete e ainda falta neste mês, com o estado de cada um: a lançar, previsto, lançado, pulado ou já nos lançamentos; Lançar, Outro valor para a conta variável (o campo abre com a média dos últimos lançamentos do modelo e diz de onde vem; vazio com os valores ocultos, e se eles forem ocultados com o campo aberto o formulário se recolhe), Pular e Desfazer; nada é lançado sozinho) e a janela "Gerenciar" com a lista dos modelos (Editar, Apagar com confirmação) e o formulário (saída ou entrada, valor, conta, categoria, dia, a cada N meses, começo e fim). Depois de lançar, a lista de lançamentos e os saldos são relidos; com os valores ocultos o dinheiro não aparece e editar pede para mostrá-los. |
| `recurring-entries.test.tsx` | Testes de marcação: cada estado da ocorrência e suas ações, entrada e saída com sinal, antes do dia previsto só pular, valores ocultos, a contagem do que falta, a lista vazia e o formulário novo e de edição; e o campo de "outro valor" (a média sugerida, sem sinal, no singular e no plural, sem dica quando não há, dica mascarada com os valores ocultos e ligada ao campo para o leitor de tela). |
| `suggestions.test.tsx` | Testes de "Gastos que voltam" e "Textos que se repetem": "Criar recorrente" antes de "Adicionar previsão", a dica com a conta, o dia e o mês de início ligada ao botão por `aria-describedby`, sem conta (arquivada ou fora da lista) só a previsão e o porquê, a categoria de receita do histórico não vem marcada, valores ocultos sem valor, dica nem botões, e o que cada botão envia a `createRecurring`/`createForecast` (api simulada), com o aviso e o erro do servidor. |
| `budget-month-cards.tsx` | O mês no topo do Orçamento: receita (a do resumo, sem transferências), gasto de todas as categorias e o que sobrou ou faltou, com a parte da receita que isso é. A palavra diz o lado ("Sobrou" ou "Faltou", "até hoje" no mês corrente), não só a cor. Sem receita explica em vez de mostrar %. Com os valores ocultos some tudo que revela valor. |
| `budget-month-cards.test.tsx` | Testes de marcação: sobrou, faltou (sem sinal, em destaque), mês de hoje, sem receita e valores ocultos. |
| `month-challenges.tsx` | Desafios do mês: `MonthChallenges` (no Orçamento: os do mês, com quanto cabe por dia, "Desistir" e o formulário no mês em curso) e `ChallengeResults` (no Fechamento: cumprido ou não). Usa o orçamento "Só em <mês>", sem registro próprio. |
| `month-challenges.test.tsx` | Testes de marcação: em curso, cumprido, passou, valores ocultos e o formulário (limite, orçamento já menor, sem histórico). |
| `forecast-tab.tsx` | Previsão (F3b): "Previsto para <mês>" (quantas realizadas e quantas cobertas por recorrente, o que está em aberto, cada previsão com "✓ Realizado" e o gasto, "Coberta pelo recorrente «X»" ou "Em aberto"), "Próximos 12 meses" (o gráfico `YearChart` e a tabela mês a mês com as colunas Previsto, Recorrentes, Parcelas e Total e "▲ previsto acima" quando o previsto das categorias com orçamento passa dele, com a nota dizendo isso; oculto, o gráfico some), "Gastos previstos" (categoria, recorrência em palavras, próxima vez; Ajustar e Remover) e "Nova previsão" (nome, categoria, valor, repete: todo mês, a cada 2, 3 ou 6 meses, todo ano, a cada 2 anos, outro intervalo ou só uma vez; primeiro e último mês). Com os valores ocultos, não edita. Carrega as sugestões depois da projeção (o servidor faz uma leitura pesada por vez); sem elas, a aba abre igual. Saldo projetado: resumo em palavras (de onde parte, as médias, onde termina ou "▼ Fica negativo em <mês>") e a coluna "Saldo no fim" (negativo com ▼ e cor); oculto, sem valores nem aviso. No padrão visual (sem borda). O resumo do saldo diz o que ainda falta entrar e sair neste mês. |
| `yearly-costs-card.tsx` | Assinaturas e outras contas que se repetem, com o custo por ano. |
| `piggy-banks.tsx` | Cofrinho dos gastos do ano: quanto guardar no mês, o andamento de cada gasto e "Já guardei". Some sem gasto que não seja mensal; oculto, sem valor nem progresso. |
| `piggy-banks.test.tsx` | Testes de marcação: valor do mês, tudo guardado, oculto e vazio. |
| `year-chart.tsx` | `YearChart`: as colunas dos próximos 12 meses. Com orçamento em algum mês cada coluna se divide em "Previsto com orçamento" e "Sem orçamento" e o traço do orçamento vale para a parte de baixo (a mesma conta do "▲ previsto acima"); sem nenhum orçamento, previsto e recorrentes, e parcelas. "Sem orçamento" usa o âmbar (`series-2`: só as duas cores validadas, sem cinza). A dica traz o total do mês, as parcelas (com orçamento) e a folga. |
| `year-chart.test.tsx` | Testes de marcação do `YearChart`: a divisão e a legenda com orçamento, a divisão de sempre sem nenhum orçamento e os valores ocultos. |
| `history.tsx` | Em Tendências, e tocar num dia ou numa célula abre os lançamentos: `MonthCalendar` (calendário de gastos do mês: tabela de domingo a sábado, quanto saiu em cada dia com o tom do valor num só matiz e o que entrou; no dia, só o número compacto, e o leitor de tela ouve o valor com a moeda) e `SpendingHistory` (gasto por categoria nos 12 meses, do mais recente para o mais antigo, tom por célula e média; rola de lado numa região com foco). Oculto: sem valores e sem tons. A coluna da categoria fica fixa ao rolar. No padrão visual (sem borda). A média deixa de fora o mês em curso e mostra "—" sem nenhum mês fechado; nos dias com fundo âmbar o número fica na cor de texto (contraste). |
| `incomplete-months.tsx` | `IncompleteMonths`: aviso dos meses em que pode faltar extrato, no Resumo e no saldo projetado (`incomplete` da API). |
| `incomplete-months.test.tsx` | Meses, contas sem repetir, sem aviso e lista longa resumida. |
| `trends-tab.tsx` | Tendências: sem nada para comparar, um convite só para importar extratos (`NoTrends`); `LifestyleCard` (renda e gasto contra os mesmos meses do ano anterior, com a leitura em uma frase), `YearOverYear` (mês ou ano até aqui contra o ano passado, por categoria) e `RhythmCard` (gasto médio por dia da semana e por dia do mês). Traz também o calendário, o mês a mês e "Guardado e investido", com qualquer histórico. |
| `unusual-spending.tsx` | Gastos fora do padrão no Resumo; "Está certo" marca o lançamento como conferido. Sem nada (ou se falhar), não aparece. |
| `unusual-spending.test.tsx` | Testes de marcação: aviso, oculto e vazio. |
| `loans-tab.tsx` | Dívidas: os totais, um cartão por dívida (saldo, parcelas, juros) e as ações "Vale adiantar?", "Ver parcelas" e "Editar"; oculto, sem valor, taxa nem ação. |
| `loan-order-card.tsx` | "Qual dívida pagar primeiro?": juros mais altos, a menor ou só as parcelas, com prazo e juros. Aparece com duas dívidas ou mais. |
| `loan-order-card.test.tsx` | Testes de `loan-order-card.tsx`. |
| `cash-relief-card.tsx` | "Quando as parcelas acabam" (Previsão): cartão e dívidas por mês, com os juros à parte, e o que fica livre. |
| `cash-relief-card.test.tsx` | Testes de `cash-relief-card.tsx`. |
| `warranties-tab.tsx` | Aba Garantias (`?aba=garantias`): o que comprou, até quando a garantia vale e a nota (PDF ou foto, até 2 MB, cifrada). |
| `transaction-row.tsx` | A linha de Lançamentos: categoria na hora, "Aplicar a parecidos", a pergunta do app em "Para resolver" e a caixa de marcar. |
| `hint-note.tsx` | A pergunta do app (transferência, devolução, soma de devoluções ou categoria) e o que o "Sim" faz. |
| `foreign-tax-card.tsx` | O IOF que veio separado da compra no exterior, em Para resolver: pôr junto ou "Não é desta". |
| `foreign-tax-card.test.tsx` | Compra, IOF e total; sem itens e valores ocultos. |
| `repeated-card.tsx` | "Parecem repetidos", em Para resolver: o que fica, o que sai e "São diferentes". |
| `repeated-card.test.tsx` | O que cada lado mostra, sem pares e valores ocultos. |
| `review-head.tsx` | "Para resolver" (`?aba=conciliar`): quanto falta, a fila um por um, as categorias reconhecidas e os outros meses. |
| `review-cards.tsx` | Em "Para resolver": renda por origem, falta receber e devoluções já ligadas (editar abre o gasto nas devoluções dele, para mudar o valor, tirar ou ligar outra; desfazer solta). |
| `review.test.tsx` | Testes de "Para resolver", da linha, da mudança de vários, das caixinhas e do aviso no Resumo. |
| `bulk-edit.tsx` | "Mudar vários": categoria, subcategoria, etiquetas, gasto fixo e conferido, só o que for preenchido. |
| `entry-table.tsx` | Lançamentos em tabela: colunas da pessoa, ordenar pelo título, edição na linha, Shift para marcar e as teclas da linha em foco; títulos e descrição fixos ao rolar. |
| `entry-table.test.tsx` | A ordem das colunas, o olho, a coluna "O app acha que é" e aceitar várias sugestões sem repetir ligação. |
| `column-picker.tsx` | Quais colunas aparecem e em que ordem (arrastar ou setas). |
| `clear-links.tsx` | "Limpar vínculos do mês" (Lançamentos): quantos há de cada tipo, quais limpar e o que muda nos totais. |
| `clear-links.test.tsx` | Testes de `clear-links.tsx`. |
| `more-filters.tsx` | "Mais filtros": pessoa, vínculo, faixa de valor, parcelados e parte de terceiros. |
| `link-marked.tsx` | "Ligar" os marcados: quanto vai em cada um antes de gravar, ou transferência entre contas. |
| `category-options.tsx` | As categorias de um `<select>`. |
| `category-options.test.tsx` | Um tipo só, a já escolhida e o estorno na entrada. |
| `signed-money.tsx` | O valor com o sinal, também para o leitor de tela. |
| `run.ts` | O tipo de "roda a ação e relê a tela". |
| `entry-changes.tsx` | "O que mudou", na janela do lançamento: a lista só é pedida ao abrir. |
| `entry-editor.tsx` | O lançamento por inteiro, novo ou aberto da lista (ADR 0043): `EntryEditor` lê e `EntryForm` mostra tudo num formulário só, com partes que abrem e fecham; no computador, em duas colunas e com os botões sempre à vista. |
| `entry-editor.test.tsx` | Testes de marcação: novo parcelado, do banco, com partes, pessoas e ligações, transferência e estorno. |
| `entry-phrase.tsx` | "Escreva numa frase", na janela de um lançamento novo: preenche o formulário e avisa se já existe um parecido. |
| `entry-insights.tsx` | Os gráficos do que está filtrado em Lançamentos: comparar grupos com o período anterior e ver dia a dia. Tocar num grupo filtra a lista. |
| `entry-insights.test.tsx` | Comparação, corte no mesmo dia, valores escondidos e o que não tem com o que comparar. |
| `entry-split.tsx` | `PartsSection` (várias categorias) e `PeopleSection` (quem deve, igual, por valor ou por %). |
| `entry-links.tsx` | Várias devoluções de uma vez, com quanto conta em cada e a soma na hora; os caminhos para o que ainda não está no app e a compra separada da fatura. |
| `entry-missing.tsx` | O outro lado que falta: a compra que o dinheiro devolveu (ou a entrada que devolveu o gasto), criada ao salvar e já ligada. |
| `subcategory-field.tsx` | Escolher ou criar a subcategoria no formulário. |
| `subcategory-list.tsx` | Em Contas e categorias: para que serve a categoria e as subcategorias. |
| `savings-card.tsx` | Caixinhas: o que o app achou no extrato, a confirmação e o texto escrito pela pessoa. |
| `box-uses-card.tsx` | "O que você pagou com a caixinha": sugestões, aceitar todas, escolher outras compras e desfazer. |
| `moved-money-card.tsx` | "Guardado e investido" no Resumo: o mês, as categorias, 12 meses e o aviso de categoria de investimento que ainda conta como gasto. |
| `receivables-tab.tsx` | Aba A receber (`?aba=receber`): quem deve, quanto, quando cobrar, já recebi, lembrar de novo e a mensagem para copiar. "Mudar datas" muda o dia de cobrar de vários; embaixo, o saldo esperado se todos pagarem nesses dias. |
| `receivables-forecast-card.tsx` | `ReceivablesForecastCard`: "Se todos pagarem no dia de cobrar", com o saldo depois de cada pagamento e a comparação com ninguém pagando. |
| `remind-many.tsx` | `RemindMany`: quem está marcado, a soma e o novo dia de cobrar. |
| `remind-many.test.tsx` | A contagem, a soma com valores ocultos e as marcações de todos e por pessoa. |
| `split-rules.tsx` | Divisões de sempre: criar, editar, apagar e usar nos gastos que já estão lançados, com a contagem antes. |
| `settle-panel.tsx` | Acerto com a pessoa: marcar o que um Pix (ou crédito) paga, parcela ou compra toda, a soma e o que é a sobra; lança na hora o que a pessoa devia. |
| `settle-panel.test.tsx` | A pessoa do crédito, a lista e o vazio. |
| `income-tab.tsx` | `IncomeTab`, Lançamentos → Por renda (`?aba=rendas`): os totais do mês e uma lista. Resgates e rendas da mesma categoria ficam numa linha que se abre nas entradas, e cada entrada no que pagou. "Está certo" confirma os gastos que estão pela ordem ("Está tudo certo", os do mês); "Escolher gastos" marca vários com a soma na tela; o rodapé diz quanto guardar para as próximas faturas. |
| `income-tab.test.tsx` | Testes de marcação: grupos, conferido, valores ocultos e a soma da escolha. |
| `entries-switch.tsx` | `EntriesSwitch`: Todos, Para resolver, Lembretes e Por renda. |
| `source-list.tsx` | O que cada entrada pagou, guardou e deixou na conta, abaixo do desenho do caminho. |
| `paid-by-section.tsx` | Na janela do gasto: de onde saiu o dinheiro e a escolha da renda ou do resgate, gravada na hora. |
| `invoice-field.tsx` | `InvoiceField`: na janela da compra no cartão, a fatura em que ela cai e a troca pela vizinha, com aviso perto do fechamento. |
| `balance-tab.tsx` | Aba Saldo (`?aba=saldo`): escolhe a conta, mostra o gráfico, a conferência e o cartão de fechar ou reabrir o mês. |
| `balance-chart.tsx` | Saldo no fim de cada dia e, embaixo, quanto entrou e saiu, com o menor saldo do mês. |
| `balance-check-card.tsx` | "Bate com o banco?": informa o saldo (ou usa o do extrato), mostra a diferença, as causas com a ação de cada uma e o ajuste. |
| `balance-tab.test.tsx` | Testes de marcação: gráfico, diferença, causas, mês fechado e valores ocultos. |
| `banks-tab.tsx` | Aba Bancos (`?aba=bancos`): chaves da Pluggy com o aceite, contas ligadas, ligar um banco a partir de um dia e desligar. |
| `starter-section.tsx` | Em Contas e categorias, "Subcategorias prontas": escolher as que servem e preencher os lançamentos em branco. |
| `starter-section.test.tsx` | O que já tem, categoria nova e quantas serão criadas. |
| `banks-tab.test.tsx` | Testes de marcação: desligado, ligado e autorização vencida. |
| `link-preview.tsx` | Prévia ao ligar um banco: quantos lançamentos entram, os que já estão no app, o saldo depois de ligar contra o do banco e a lista. |
| `link-preview.test.tsx` | Testes de marcação: contagem, saldo que não bate e valores ocultos. |
| `bank-refresh.tsx` | Ao abrir Finanças, traz o que é novo das contas ligadas (no máximo a cada 12 horas) e avisa o que renovar. |
| `cash-ahead-card.tsx` | Próximos dias, na aba Saldo: o dia em que falta dinheiro, o que resolveria e as contas marcadas. |
| `paying-card.tsx` | "Você está pagando pelos outros", no topo de A receber: total, há quanto tempo, por pessoa e o que já desistiu no ano. |
| `receivable-form.tsx` | Formulário do lembrete: quem, quanto (só no avulso), descrição, datas, observações, todo mês e o gasto de que veio. |
| `entry-purpose.tsx` | "O que é este dinheiro?": a pergunta que decide o que a janela do lançamento mostra, e a outra ponta do que só mudou de conta. |
| `entry-debts.tsx` | "Paguei o que eu devia", na janela do lançamento: as compras de outra pessoa que este dinheiro paga, já anotadas ou novas. |
| `payables-card.tsx` | "Você deve", na aba A receber e a pagar: total, por pessoa, como pagar, lembrar de novo, pagar uma ou todas (ligando ao Pix) e desfazer. |
| `payables-card.test.tsx` | Testes de marcação de "Você deve": lista, total, valores ocultos e pago sem lançamento. |
| `people-bars.tsx` | Total por pessoa com barras, igual no que te devem e no que você deve. |
| `debts-balance.tsx` | Os dois lados juntos: te devem, você deve, o que sobra e quem está dos dois lados. |
| `card-debt.tsx` | A compra no cartão como dívida: a fatura dela, na janela do lançamento, e as faturas a pagar em A receber e a pagar. |
| `card-debt.test.tsx` | O que falta das faturas, a paga de fora e a fatura com escolhas diferentes. |
| `invoice-source.tsx` | Em Cartões: a renda ou o resgate que paga a fatura inteira. |
| `source-options.tsx` | `SourceSelect`: o campo "foi pago com" do gasto e da fatura, por tipo (renda principal, lucros, resgates, outras e rendimentos); a lista comprida abre só com as principais e um botão mostra todas. |
| `source-options.test.tsx` | Os grupos, na ordem que a API manda, e a lista comprida que abre curta sem perder a escolha atual. |
| `entry-reminder.tsx` | Na janela do lançamento: o lembrete (motivo e dia) e as pessoas ligadas. |
| `reminders-tab.tsx` | Lançamentos, Lembretes (`?aba=lembretes`): para agora, mais adiante e sem dia; resolvido, lembrar de novo e abrir. |
| `reminders-tab.test.tsx` | Testes de marcação da lista de lembretes. |
| `entry-picker.tsx` | Escolher o lançamento de um valor a receber: o gasto de que veio ou a entrada que pagou, com busca. |
| `saved-money.test.tsx` | Testes de marcação: caixinha que paga, guardado e investido, fatura num gasto só e a receber. |
| `loan-form.tsx` | Cadastro do contrato e, se quiser, o saldo que o banco mostra. |
| `loan-details.tsx` | Simulação de adiantar (acabar antes, parcela menor, comparação com um investimento) e a tabela de parcelas. |
| `loans-tab.test.tsx` | Testes de marcação: situação, vazio, oculto, terminada e a simulação. |
| `rewards-card.tsx` | Cashback, pontos e milhas, no fim da aba Cartões: saldo, o que vence (aviso a 60 dias) e o que voltou no ano contra a anuidade. |
| `rewards-card.test.tsx` | Testes da linha do programa: números, oculto e sem validade. |
| `reward-form.tsx` | Cadastro do programa. |
| `fixed-costs-card.tsx` | `FixedCostsCard` (Tendências): o que já estava comprometido antes do mês pelos recorrentes, a parte da renda média, o variável do mês fechado e o mesmo mês do ano anterior. |
| `fixed-costs-card.test.tsx` | Testes de marcação: números, convite sem recorrentes e valores ocultos. |
| `trends-tab.test.tsx` | Testes de marcação: quanto do aumento virou gasto, diferenças em palavras, pouco histórico e valores ocultos (sem dinheiro, porcentagem, tom nem leitura). |
| `personal-inflation.tsx` | "Sua inflação": quanto o gasto mudou em 12 meses, contra o IPCA, no total e nas 6 categorias que mais mudaram. |
| `personal-inflation.test.tsx` | Testes da frase, da tabela, do oculto e de pouco histórico. |
| `rules-tab.tsx` | Regras (F3c): como a ordem funciona, "Criar regra" (descrição contém, categoria com gastos e receitas separados, conta ou todas, valor de/até), "Testar" (em quantos casa, quantos mudam, quantos ficam à mão e até 5 exemplos), "Suas regras" com filtro por texto ou categoria, conta e faixa em palavras, Ajustar (salvar ou apagar). Com os valores ocultos, a faixa some e não cria nem edita. Mostra as sugestões de regra acima da lista. No padrão visual (sem borda). "Preencher também": nome, subcategoria, etiquetas e conferido. Mostra 10 regras e "Ver as N regras"; filtrando, todas as que casam. |
| `rule-table.tsx` | "Colar várias": as linhas da planilha, a prévia de cada uma e a criação de todas as regras. |
| `rule-differences.tsx` | "Você tem escolhido outra categoria": muda a regra com um toque ou deixa como está. |
| `learning.test.tsx` | Testes da marca "automático", da soma de devoluções e do recado da importação. |
| `suggestions.tsx` | Sugestões pelo histórico: `RecurringSuggestions` ("Gastos que voltam" na Previsão: nome legível, recorrência, último mês, quantas vezes, valor; categoria marcada, "Criar recorrente" (com o dia e a conta da cobrança mais recente; some quando a conta está arquivada) e "Adicionar previsão") e `RuleSuggestions` ("Textos que se repetem" em Regras: categoria marcada quando as escolhas concordam e "Criar regra"). Nada grava sem o clique; com os valores ocultos, não aceita. No padrão visual (sem borda). `RuleSuggestions` mostra 5 textos e "Ver os N textos". |
| `charge-alerts.tsx` | No Resumo do mês em curso: `ChargeAlerts` ("Cobranças para conferir": ficou mais caro ou veio repetida; some quando não há) e `YearFeesNote` (juros, tarifas e IOF do ano, e o que mais pesou). |
| `charge-alerts.test.tsx` | Testes de marcação: vazio, quanto subiu, quantas vezes e em que dias, soma do ano e valores ocultos. |
| `transactions-tab.tsx` | Lançamentos do mês, com o cartão "Recorrentes do mês" no topo (`recurring-entries.tsx`), com filtros (banco, conta, fonte, categoria, subcategoria, sem categoria) e busca na descrição feita no navegador (o texto não vai à API), categoria trocada na própria linha com a oferta "Aplicar a parecidos" (cria a regra), "pela regra" quando a regra escolheu, transferência com "Não é transferência", e o formulário de lançamento à mão (saída ou entrada; editar com os valores ocultos pede para mostrá-los). Os do extrato só mudam a categoria. Lista vazia diz o motivo (sem conta, filtro ou mês) e oferece a saída. Mostra 50 por vez (`lib/paging.ts`): "Mostrando N de M" e "Mostrar mais"; trocar de mês ou de filtro volta à primeira página. No padrão visual (sem borda). |
| `saved-filters.tsx` | `SavedFilters`: os filtros de lançamentos que a pessoa guarda com um nome, só neste navegador (o texto procurado não vai à API). |
| `cards-tab.tsx` | Cartões (F2): a fatura que vence no mês (fechamento, vencimento, total, pago, situação em texto), compras e estornos, parcelas previstas (não somam), o botão de passar para a fatura vizinha nas compras perto do fechamento e "Pagar fatura" (conta pagadora da mesma moeda, valor que falta; vira transferência). Sem cartão, leva a cadastrar. Aviso de pagamentos do extrato ainda não ligados (leva ao Resumo); pagar também a fatura aberta (antecipado); só contas não arquivadas; o formulário acompanha o que falta e o "ocultar valores". Bloco "Limite": usado de limite, barra, situação em palavras (folgado, perto do limite, passou) e disponível ou quanto passou; oculto, sem valores, barra nem situação. No padrão visual (sem borda); fatura com o mesmo sinal do extrato (compra "−", estorno "+" em verde). Textos (2026-12-17): pagamento da fatura ainda não confirmado "aparece como devolução de compra e a fatura fica em aberto"; pagar diz que o valor sai da conta mas não conta como gasto. |
| `invoice-check.tsx` | Conferir a fatura com o total do banco: bate, falta ou sobra, e onde olhar. |
| `upcoming-invoices.tsx` | Próximas 6 faturas: o já lançado e as parcelas a vir. |
| `cash-or-installments.tsx` | "À vista ou parcelado?" (`CashOrInstallments`), no fim da aba Cartões: compara o preço à vista com as parcelas, com o dinheiro rendendo até cada uma, e mostra os juros embutidos. Só simula. |
| `accounts-tab.tsx` | Contas em cartões (`AccountCard`: de onde vem a conta (Open Finance, arquivo ou manual; a ligada ao banco não se apaga), banco e final, nome, saldo em destaque, tipo, lançamentos e saldo inicial; nova, editar com os valores ocultos pedindo para mostrá-los, arquivar, esquecer o número, apagar com APAGAR quando há lançamentos), categorias (nova, renomear, apagar levando para a de sobra); as regras saíram para a aba Regras (F3c). Cartão: dias de fechamento e vencimento, limite e conta que paga a fatura. Explica como usar "Para terceiros (a receber)". Cada categoria tem "Não contar" (fora dos totais). No padrão visual (sem borda). Conta nova pergunta "Quanto tem na conta agora?"; quem vai importar meses passados abre "Saldo no começo do dia" com a data, e cartão pede "Dívida antiga", com exemplo. |
| `accounts-tab.test.tsx` | Testes de marcação do cartão da conta: banco, final, nome e saldo em destaque, plural dos lançamentos, arquivada, valores ocultos e os nomes acessíveis de editar e apagar. |
| `import-tab.tsx` | Importar OFX: conta, arquivo, prévia (novas e já existentes, categoria pelas regras, linhas com problema, saldo do banco, avisos de outra conta ou moeda com atalho para a conta certa) e confirmação; lista de extratos importados com Desfazer. F2: aceita OFX, CSV e XLSX; planilha nova abre "Quais colunas são o quê?" (primeiras linhas, data, descrição, valor ou débito e crédito, formato da data, gasto positivo) e refaz a prévia; avisa fatura de cartão em conta e o contrário. "Trocar colunas" na prévia de planilha (com as atuais preenchidas), identificador da linha, inversão de sinal só com a coluna única de valor, amostra com números ocultos quando os valores estão ocultos e "Linha" nos erros de planilha. O campo aceita vários arquivos; com dois ou mais, entra o lote. Depois de importar, "Ver os lançamentos de <mês>". No padrão visual (sem borda). Linhas que parecem um lançamento já criado por um recorrente ficam de fora por padrão: a caixa "Deixar de fora" (`skip-recurring.tsx`) as traz de volta, a coluna Situação diz "fica de fora" com o recorrente e a data, e a mensagem final conta as deixadas de fora e como trazê-las (desfazer o extrato e importar de novo sem a caixa). A planilha da própria pessoa traz também categoria, subcategoria, loja e parcela, com as colunas achadas pelo cabeçalho. |
| `skip-recurring.tsx` | `SkipRecurringOption`: a caixa "Deixar de fora N linhas que parecem já lançadas por você, por um recorrente ou por outro arquivo" das importações (marcada por padrão; some quando a prévia não achou nenhuma; desmarcada mostra, ligado à caixa por `aria-describedby`, o aviso de que a linha entra em dobro) e `RecurringNote` (qual recorrente, com o valor e a data do lançamento, valor oculto quando os valores estão ocultos). |
| `skip-recurring.test.tsx` | Testes de marcação: some sem linhas, singular e plural, o aviso só desmarcado e ligado à caixa, e a nota com o valor visível e oculto. |
| `batch-import.tsx` | Lote de extratos: prévia de todos numa chamada, resumo por arquivo (novos, repetidos, período, entradas e saídas), conta reconhecida pelo número e trocável, linhas fechadas em "Ver linhas", importar de uma vez e o que foi recusado; avisa acima de 20 arquivos ou 2 MB. Marca o que parece transferência. No padrão visual (sem borda). Uma caixa "Deixar de fora" vale para o lote todo; o resumo de cada arquivo conta as linhas que parecem recorrentes e a lista as marca. Um arquivo cujas únicas linhas novas são as deixadas de fora por recorrente não é enviado (não há o que importar). |
| `transaction-receipts.tsx` | Comprovantes de um lançamento (PDF ou imagem, até 2 MB, cifrados na API): lista só ao abrir, baixar (sempre como arquivo), anexar e apagar (com confirmação, porque não dá para recuperar). |
| `tag-totals.tsx` | Soma por etiqueta no ano do mês escolhido. |
| `tag-limits.tsx` | Teto por etiqueta (viagem, obra): quanto já foi, quanto sobra ou passou, e o período. |
| `tag-limits.test.tsx` | Testes de marcação: sobra, passou do teto, prazos e valores ocultos. |
| `investments-check.tsx` | Em Bancos: compara as quantidades do banco com as do app e lista só o que difere. |
| `investments-check.test.tsx` | Testes de marcação: diferenças, tudo igual e valores ocultos. |
| `linked-account.tsx` | Em Bancos, uma conta ligada: tipo, final do número, banco, última leitura, "Mudar nome" e "Desligar". |
| `kind-filter.tsx` | `KindChips`: filtro das contas por tipo, em Bancos e em Contas; some com um tipo só. |

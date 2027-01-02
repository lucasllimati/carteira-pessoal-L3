# Guia das telas

Tudo o que a Carteira faz, tela por tela e na ordem do menu. Este arquivo muda junto com o app: um teste (`apps/web/src/lib/screens-doc.test.ts`) falha se uma tela ou aba ficar de fora.

**Última atualização:** 01/01/2027.

## Como o app é organizado

| Grupo do menu     | Itens                                                                                                      |
| ----------------- | ---------------------------------------------------------------------------------------------------------- |
| (topo)            | Visão geral                                                                                                |
| **Investimentos** | Posições, Renda fixa e reserva, Proventos, Análise, Compras e vendas, Importar, Imposto de renda           |
| **Dia a dia**     | Finanças, Patrimônio, Pendências, Agenda, Resumos                                                          |
| **Seu avatar**    | Carteiras e família, Glossário, Lixeira, Conta e privacidade, tema e Sair; Administração para quem cuida do servidor |

- **No computador**, o menu fica do lado esquerdo e as telas irmãs viram abas no topo. O que é de conta e ajuda fica no menu do avatar, no canto de cima.
- **No celular**, a barra de baixo tem Início, Finanças, **+** (adicionar), Posições e Mais.
- **Quem só usa Finanças** vê apenas o grupo Dia a dia.

### O que vale em todas as telas

- **Ocultar valores:** esconde todo dinheiro da tela com um toque.
- **Ir para… (Ctrl + K):** acha qualquer tela pelo nome.
- **Carteira em uso:** troca entre as suas carteiras, no topo.
- **Cotações:** são opcionais. Ligadas, só os códigos dos ativos saem do computador, nunca quantidades ou valores.
- **Reais e dólares:** aparecem separados, com a chave de moeda onde há os dois.
- **Selos no menu:** pendências, DARF, orçamento estourado e preço abaixo do teto.
- **Tema claro ou escuro**, e tabelas que podem ser baixadas em planilha.
- **Legenda dos gráficos:** toque num nome para esconder ou mostrar aquela série; a escala se ajusta.
- O app organiza e calcula. Ele não recomenda compra nem venda e não opera na corretora.

---

## Visão geral (`/`)

O retrato dos investimentos hoje.

- **Investido hoje:** o valor da carteira em Tudo, Reais ou Dólares, com a bolsa em 12 meses desenhada ao fundo.
- **Quatro números:** lucro na bolsa, proventos em 12 meses, rentabilidade (12 meses e total) e dividend yield, com o yield on cost.
- **Frase-resumo:** como a bolsa foi no mês contra o CDI, os proventos e quantos ativos estão abaixo do preço teto.
- **O que fazer agora:** pendências, compras para rebalancear e oportunidades, com filtro por tipo (ações, FIIs, stocks...).
- **Próximos 7 dias:** contas, faturas, DARF, proventos, vencimentos e lembretes, cada um com o dia, o que é e o valor. As cobranças da mesma pessoa viram uma linha com a soma; toque nela para ver do que é cada uma. Embaixo fica o total a receber e a pagar. Mostra também o que mudou desde a sua última visita.
- **Gráficos:** evolução do valor de mercado e do aplicado; proventos mês a mês.
- **Onde está o dinheiro:** por classe ou por ativo, com o peso de hoje. O traço na barra é a meta; em Tudo, o número diz de qual moeda ela é ("30% dos reais"), porque a barra é a carteira inteira. Passe o mouse ou toque na barra para ver quanto falta ou passa. **Ver na minha carteira** simula o peso dos ativos que você acompanha.
- **Quanto a bolsa cresceu:** em 1, 3, 6, 12 e 24 meses e no total, separando dinheiro novo de valorização.
- **Quanto a bolsa rendeu:** este mês, este ano e desde o início, cada um com o ganho em reais e em %, o CDI e os proventos. Se faltar a cotação do dólar, mostra a parte em reais e avisa.
- **Hoje no mercado:** quais ativos mais mexeram no seu dinheiro.
- **Reserva de emergência:** quantos meses de gasto ela cobre.
- **Primeiros passos:** o que falta configurar, até terminar.

---

# Investimentos

## Posições: Ativos (`/carteira`)

Tudo o que você tem na bolsa.

- **Coisas para conferir:** preço estranho, custo faltando, provento que não bate ou código que mudou, com o botão para corrigir. Fica numa linha só; toque para abrir a lista.
- **Visão Por classe:** uma caixa por classe, reais e dólares na mesma lista, com valor, variação, rentabilidade, proventos, peso, meta e a linha do preço em 12 meses. Clique em qualquer ponto da caixa para abrir ou recolher; arraste pelos seis pontinhos (ou use as setas do teclado neles) para mudar a ordem.
- **Tabela de ativos:** quantidade, preço médio, preço atual, variação, rentabilidade com proventos, dividend yield, yield on cost, valor, peso, meta, "Comprar?" com o motivo e corretora. Toda coluna ordena.
- **Preço atual:** toque para ver a variação de hoje, 7, 30, 60, 90 dias e 12 meses.
- **Visão Balanceamento:** meta de cada ativo, quanto falta ou sobra, preço teto e troca de classe. No preço teto, a sugestão sai do método Bazin (6%) ou da taxa do Tesouro IPCA+ de hoje mais um prêmio que você escolhe.
- **Metas por classe:** a divisão desejada, o plano de aporte e a meta Brasil × exterior. Aceita classes criadas por você.
- **Vendas**, **E se eu não tivesse vendido?** e **Direitos e recibos** ficam recolhidos numa linha cada; toque para abrir.
- **Acompanhados:** os ativos que você segue sem ter ficam na caixa da classe deles (ações, FIIs…), em cinza e fora das somas, com preço, desempenho e yield. Cada um traz também o setor, a faixa de preço de 12 meses, a rentabilidade do ano com os proventos, quanto pagou por cota e, com preço teto, a distância até ele e quanto renderia comprando nele. Quem tem a maior nota vem primeiro. **Editar** muda a nota (quanto quer comprar), preço teto, anotação e classe, leva ao setor e à gestora, ou para de acompanhar. **Acompanhar um ativo** e **Ver na minha carteira** (simula quanto cada um pesaria, sem gravar) ficam no alto da lista.
- **Vendas:** cada venda, por ano e por ativo, com resultado e custos. "E se eu não tivesse vendido?" compara com hoje.
- **Direitos e recibos de subscrição:** abertos e encerrados.

## Posições: Exterior e dólar (`/exterior`)

A conta em dólar.

- Registro de cada conversão, com IOF e taxa, e a ligação com o lançamento do banco.
- Saldo em dólar, dólar médio pago e quanto as taxas custaram.
- **Ganho de verdade:** o resultado em reais, com o câmbio.
- Gráfico do valor, do preço do dólar ou das taxas.

## Posições: Número mágico (`/metas`)

Quantas cotas fazem o rendimento de um mês comprar uma cota nova.

- Por ativo: quantidade, rendimento por cota, número mágico, quanto falta e níveis.
- **Metas em etapas**, por quantidade ou por valor, para um ou vários ativos.
- **Aporte do mês:** planejado e feito.
- **Tenho um valor para aportar:** o que comprar para fechar mais metas.
- **Mês a mês:** a evolução de cada ativo desde janeiro.

## Posições: Comunicados (`/comunicados`)

O que as empresas e os fundos que você tem ou acompanha publicaram, com o link do documento oficial.

- **Próximas assembleias:** data, ativo e a convocação.
- **Lista de conferência:** "Para ver", "Ver depois", "Já vi" e "Dispensados". Marque um por um ou a lista inteira; dá para desfazer. O que você marca fica guardado, mesmo se vender o ativo.
- **Filtros** por ativo, período e tipo: fato relevante, resultado, relatório gerencial, assembleia, apresentação, aviso aos acionistas, oferta de cotas e outros.
- Vem da CVM, que atualiza cerca de uma vez por semana; a tela diz até que dia ela publicou. Fundos de infraestrutura e ETFs entregam pouca coisa por lá.

## Posições: Cadastro dos ativos (`/cadastro`)

- Setor, segmento, gestora, administrador e região de cada ativo, em ordem alfabética e com filtro por tipo. Para separar um grupo seu, crie uma classe em Posições, nos pesos-alvo; a categoria só aparece para quem já tinha escrito alguma. Os ativos que você só acompanha vêm na mesma lista, em cinza.
- Sugestão automática de setor pela B3 e de gestora dos FIIs pela CVM, também para os fundos de infraestrutura (FI-Infra) mais conhecidos.
- Gestora e administrador aparecem com o nome curto ("Kinea", "BTG Pactual"), igual na lista e nos gráficos; a razão social completa aparece ao passar o mouse e ao editar. Setor e segmento escritos de outro jeito ("logistica") passam para a grafia padrão.
- Preenchimento de vários ativos de uma vez e filtro "Só o que falta cadastrar".
- **Códigos que mudaram:** junta o histórico do código antigo com o do novo.

## Tela do ativo (`/ativo`)

Abre ao tocar no código de qualquer ativo.

- Posição e desempenho; avisos daquele ativo; evolução; quantidade ao longo do tempo.
- **Proventos:** recebidos por mês e tipo, yield on cost e o que vai cair.
- **O que o ativo já pagou:** proventos por ação e desdobramentos desde 2000.
- **Ações:** P/L, P/VP e lucro em 5 anos. **FIIs:** P/VP, vacância, cotistas e histórico.
- **Indicadores e colocação:** rentabilidade, proventos, P/L, P/VP, ROE, vacância, oscilação e maior queda, com o lugar dele entre os seus do mesmo tipo e os acompanhados. Toque num deles para ver a lista. Num FII, também o lugar em patrimônio e cotistas entre todos do mercado.
- Rentabilidade contra os índices e, no exterior, ganho do preço × ganho do dólar.
- **Por que comprei ou vendi:** as decisões daquele ativo no diário.
- Anotações livres, cadastro e simulação de venda.
- **Histórico completo:** compras, vendas, proventos e eventos, todos com "Editar".

## Conferir posição (`/conferir-posicao`)

Compara a quantidade de cada ativo com a posição copiada da B3 e mostra só o que difere. Nada é enviado.

## Renda fixa e outros (`/renda-fixa`)

Tesouro, CDB, fundos, cripto, previdência e saldo em conta.

- **Tudo junto:** caixinhas, CDB, LCI e LCA, Tesouro e fundos num quadro só, com três visões:
  - **Onde está:** por tipo, banco, indexador ou prazo. A rosca acompanha a divisão e o grupo aberto. Toque num grupo para ver os investimentos e num investimento para abrir.
  - **Quanto rende:** a taxa ao ano de cada um, da maior para a menor, e cerca de quanto dá por mês. Diz também quais estão sem taxa no cadastro.
  - **Próximos 12 meses:** quanto deve render por mês, por tipo, antes do imposto.
- Valor de hoje, aplicado e rendimento, por classe.
- **Janela do investimento**, em duas colunas: valor, rendimento, ações, projeção e quanto deve render por mês de um lado; gráfico do real contra o projetado, rendimento por mês e movimentos do outro. Aportar, resgatar, atualizar o saldo e encerrar ficam nela.
- **Caixinhas e cofrinhos:** saldo por banco, rendimento pela taxa, atualizar saldo e histórico.
- **Dividir em caixinhas:** separa o total que o banco manda junto, com nome e valor para cada uma.
- **Cuidar só à mão:** desliga a comparação automática de uma caixinha com o banco. "Comparar com o banco" religa.
- **Quando o dinheiro volta:** vencimentos por ano e por prazo.
- **Venceu:** liga o dinheiro que caiu ao investimento vencido e encerra.
- **Cobertura do FGC** por banco, com as caixinhas somadas no banco delas (as de fundo ou Tesouro ficam fora), e **previdência** (PGBL e alíquotas).

## Renda fixa: Comparador (`/renda-fixa/comparador`)

Qual rende mais depois do imposto? Compara até seis opções, e a conta se refaz sozinha a cada mudança. Nada é salvo.

- **E se os juros ou a inflação mudarem?** Soma ou tira até 2 pontos por ano e refaz tudo. A inflação aparece quando alguma opção rende IPCA.
- **O resultado:** do maior líquido para o menor, com uma barra do que fica com você e do que vai de imposto, a taxa líquida, o CDB equivalente e a diferença contra a opção escolhida em **Comparar com**.
- **E se você resgatar antes?** Um gráfico da diferença ou do valor recebido em cada data, e quem fica na frente em cada trecho.
- **O mesmo dinheiro em outros prazos:** 6 meses, 1, 2, 3 e 5 anos lado a lado, com o maior de cada prazo em destaque.

## Renda fixa: Tesouro (`/renda-fixa/tesouro`)

- As taxas do Tesouro Direto para quem compra hoje, por tipo: IPCA+, Prefixado, Selic, Renda+ e Educa+ e os que pagam juros a cada seis meses.
- Quanto cada taxa mudou no mês e em um ano, e o preço do título. Toque no nome para ver o gráfico de três anos.

## Renda fixa: Reserva de emergência (`/reserva`)

- Quanto você tem, onde está e quanto está travado até o vencimento.
- Meta em meses de custo e quantos meses já estão cobertos.
- Rendimento mês a mês.

## Proventos (`/proventos`)

- **Filtros da tela:** tipo, classe e ativo, numa linha no topo. Valem para tudo abaixo, também para o extrato.
- **Indicadores:** este mês, este ano, 12 meses fechados (com média, dividend yield e yield on cost) e total. No começo do mês ou do ano, enquanto nada caiu, aparecem o mês ou o ano passado no lugar do zero.
- **O que você recebeu e o que esperar:** um quadro só. No alto, o mês em curso: o que já caiu, o confirmado (já tem data e valor) e a projeção, cada um num tom de verde, com o total esperado. Por ativo, diz de onde veio a projeção; **Já anunciou?** lança o valor anunciado no lugar dela.
- **Abaixo, o que você recebeu:** o período à escolha, em colunas por mês ou por ano, dividido por classe, tipo ou setor. No gráfico, a coluna do mês em curso mostra também o confirmado e a projeção. Por ativo, traz a média por mês e por cota; passar o mouse ou tocar num valor abre o que entrou na conta.
- **O que vem pela frente:** os próximos 12 meses, com a escolha entre **Tudo**, **Confirmado** (já tem data e valor) e **Projeção** (pelo que cada ativo costuma pagar). Abra um mês para ver quais ativos pagam, quanto, em que dia e de onde saiu cada projeção.
- **A conta de cada ativo, por cota** e **Projetado e o que caiu** ficam dentro de "O que vem pela frente".
- **Calendário:** o mês com os pagamentos e as datas com. Toque num dia para ver só ele. "Incluir os que acompanho" traz a data-ex dos ativos da lista de acompanhamento. Toque num nome da legenda para esconder ou mostrar aquele tipo.
- **Histórico mês a mês:** por ano, ativo, classe ou tipo, com melhores meses e planilha.
- **Evolução contra o ano passado**, em porcentagem e em reais.
- **Últimos pagamentos:** 3, 6, 12 ou 24 de cada ativo, por cota ou pelo valor que caiu, com média, menor e maior.
- **Ordem das tabelas:** toque no nome da coluna para ordenar; de novo, inverte. O extrato tem a escolha da ordem ao lado do título.
- **Esperado e o que caiu na corretora:** o extrato da corretora ligada ao lado dos proventos, com o que faltou em destaque. "Lançar" grava o valor que caiu.
- **Buscar proventos:** procura na B3 e no Yahoo o que falta e o que está diferente. O período pode ser o mês passado e este, só um deles, os últimos anos, desde a primeira compra ou as datas que você escolher.
- **Buscar sozinho todo dia:** ligado em Buscar proventos, procura uma vez por dia, do começo do mês passado até hoje (ou desde a última busca, se faz mais tempo), e lança o que falta como estimado. Vale para este navegador e precisa das cotações ligadas.
- **De quem os seus proventos dependem:** o maior pagador, os três maiores e a média por mês se o maior parar.
- **Quais contas os proventos já pagam** e quanto falta investir para pagar mais uma.
- **De qual ativo é este dinheiro?** Acha o provento pelo dia e valor do depósito.
- Crescimento acima da inflação e extrato com registro e correção à mão.

## Proventos: Aluguel de ações (`/aluguel`)

- O que está emprestado, o rendimento por ativo e por ano, e os contratos.
- Leitura das notas em PDF.
- **Vale a pena alugar?** Taxa líquida por ação em 12 meses.

## Análise: Desempenho (`/analise`)

- Filtros de moeda e classe e busca por ativo.
- **Evolução** do valor de mercado e do aplicado, com o ganho em reais e em porcentagem. A escala se aproxima dos valores, e a faixa entre as duas linhas é o ganho ou a perda.
- **Rentabilidade** contra CDI, Selic, IPCA, Ibovespa, IFIX, dólar, S&P 500 ou até 3 ativos à escolha. Por mês e por ano.
- **De onde veio o resultado:** por classe, e os ativos que mais ajudaram ou atrapalharam.
- **Mês a mês:** quanto a bolsa ganhou ou perdeu em cada um dos últimos 12 meses, o melhor e o pior, e quantos foram positivos. Embaixo, o **Resumo do mês** de cada ativo ou tipo: começo, o que entrou, proventos, fim e ganho.
- **Como a carteira mudou:** hoje contra uma data.
- **Onde a carteira está concentrada:** um mapa com um bloco por ativo, do tamanho do que vale. Escolha **Variação de hoje** para ver em verde quem subiu e em vermelho quem caiu.
- **De onde veio o ganho** e, abaixo, **Quanto cada tipo somou por mês**.
- **Quanto custa a carteira por ano**, rankings e ganho do dólar.
- **Resumo para o assessor:** um arquivo com ou sem valores.

## Análise: Oportunidades (`/analise/oportunidades`)

- Cotação contra o preço médio e o preço teto, uma linha por ativo; toque para abrir a faixa de preço. Filtros por tipo, ativo e situação (abaixo do que paguei, abaixo ou acima do teto). O período (30, 60, 90 e 120 dias, 6 e 12 meses) muda o gráfico, a variação e a faixa de preço de todos, também dos acompanhados.
- **Comprar para rebalancear:** primeiro a sugestão (o mais longe da meta e quem vem depois); a lista inteira abre no toque.
- **Lista de acompanhamento:** ativos para comprar depois, com preço teto, P/VP máximo e anotação. Dê uma **nota de 1 a 5** para quanto quer comprar cada um, direto na linha: os de maior nota vêm primeiro. Também dá para ordenar pelo mais perto do teto ou pelo código. A nota é sua; o app não recomenda. Cadastra na mesma janela de Posições. Em **Quanto vou aportar**, dentro de cada classe, quem tem a maior nota vem antes; o valor de cada um não muda.

## Análise: Ações (`/analise/acoes`)

As suas ações lado a lado: valor, P/L, P/VP, lucro sobre o patrimônio e proventos. Embaixo, a rentabilidade só das ações.

## Análise: FIIs (`/analise/fiis`)

Os seus fundos lado a lado: P/VP de hoje e médio, rendimento, vacância, cotistas e valor patrimonial. Traz os avisos dos fundos e a comparação com o IFIX.

## Análise: Gráfico (`/analise/grafico`)

- **Ativos:** os da carteira e os que você acompanha, com o preço e a variação do dia. Toque num para ver o gráfico; "Acompanhar" põe um novo. O **Dólar** está sempre no fim da lista.
- **Gráfico do preço** em 1, 3 e 6 meses, 12 meses ou 3 anos, com as médias de 20, 50 e 200 pregões e os dias em que você comprou e vendeu. As bandas de Bollinger aparecem se você marcar. Toque num nome da legenda para esconder a linha.
- **Medo e ganância em cripto:** aparece no gráfico de uma cripto sua, de 0 a 100, com o de 7 e 30 dias e um ano atrás. Mostra o humor do mercado, não o que fazer.
- **Força do movimento (IFR):** de 0 a 100, se o preço subiu ou caiu rápido nos últimos pregões.
- **Alertas de preço:** avisar quando um ativo **subir** ou **cair** até um valor. O que chegou aparece na Visão geral e, com os avisos de preço ligados em Conta, no celular, uma vez por dia.
- O app não compra nem vende: para negociar, use a corretora.

## Análise: Comparar (`/analise/comparar`)

Até cinco ativos lado a lado, da carteira ou de fora (precisa das cotações):

- **Gráfico:** a rentabilidade em 12 meses, 2 ou 5 anos, com proventos ou só o preço, em reais.
- **Tabela:** rentabilidade, proventos em 12 meses, P/L, P/VP, ROE, vacância, oscilação e maior queda, com a colocação de cada um. Embaixo, o que você tem de cada um.

## Análise: Risco (`/analise/risco`)

- **Quedas da bolsa:** quanto está abaixo do pico, a maior queda, o tempo para voltar e o pior período de 12 meses.
- **Cada queda, dia a dia:** gráfico da distância até o pico, com o Ibovespa ao lado.
- **Contra o CDI:** quando foi o melhor momento e quanto a bolsa ficou para trás desde então.
- **Risco e retorno:** cada ativo pela oscilação do preço e pela variação em 12 meses, do tamanho do que você tem, com a tabela ao lado. Compara a oscilação da sua bolsa com a do Ibovespa.
- **E se o mercado cair?** Simula a queda na sua carteira.
- **Concentração:** limite por ativo e por classe, e quem passou.
- **Distribuição:** por tipo, categoria, corretora, ativo, setor, segmento, região, gestora e administrador, com a meta ao lado. Em rosca, barras, barra de 100% ou diagrama (do tipo ao ativo, por setor ou segmento).
- Exposição ao dólar, renda fixa por instituição e quanto falta em cada classe para voltar à meta.

## Análise: Simulador (`/analise/simulador`)

Quanto o patrimônio pode virar com aporte, prazo e rendimento, com faixas de chance. Guarda cenários.

## Compras e vendas (`/lancamentos`)

- Compras e vendas em gráfico: **por mês**, **por tipo** de ativo ou **ano a ano** (este ano contra o anterior, até o mesmo dia).
- Atalho para o resumo do mês de cada ativo, na Análise.
- Extrato com busca e filtros de período, tipo, origem e corretora.
- Lançar, repetir, editar e excluir. A venda aparece em vermelho.
- Definir a corretora de vários de uma vez.
- Exportar ou editar tudo na planilha.

## Compras e vendas: Diário de decisões (`/decisoes`)

Por que você comprou, vendeu ou manteve.

- **Anotar uma decisão:** o ativo, o motivo e o que faria você vender.
- **Espera antes de agir:** 1, 7 ou 30 dias. No fim, o app pergunta: "Fiz" ou "Desisti".
- **Para rever agora:** seis meses depois, o lembrete para reler.
- **Como se saiu?** Decidi bem, em parte ou mal, e o que aprendi.
- **Ativos sem motivo escrito**, para começar por eles.
- **Números do processo:** quantas foram revistas e quantas esperaram até o fim.

## Importar investimentos (`/importar`)

- Excel da B3 (Negociação e Movimentação), nota de corretagem em PDF, modelo CSV ou a planilha editada.
- Prévia antes de gravar e "Desfazer" em cada importação.
- **Pasta de notas e extratos:** mostra os arquivos novos (Chrome e Edge no computador).
- Liga e desliga as cotações.

## Receber arquivo (`/receber`)

No Android, recebe um arquivo pelo "Compartilhar" e pergunta para onde mandar.

## Imposto de renda (`/imposto`)

- **Mensal (DARF):** vendas do mês contra o limite de isenção, valor, código e vencimento, prejuízo a compensar e registro do pagamento.
  - **O ano mês a mês:** os 12 meses numa grade, com base e imposto de cada tipo (ações, FII e day trade), situação, pagamento e quanto as vendas ocuparam do limite de isenção. Tocar no mês leva ao detalhe.
- **Declaração (IRPF):** abre com o resumo por ficha do programa da Receita: onde clicar, subtotal, copiar e a marca de "preenchida" (fica só neste navegador). Depois, ficha por ativo na ordem do programa, rendimentos por código com botão de copiar, o que falta para declarar e o pacote para o contador. As fichas dos ativos vêm fechadas: clique no ativo para abrir a dele, ou use a busca por código ou nome.
- **Exterior (anual):** vendas, proventos e bens do exterior, com a PTAX.
- **Prejuízo que pode ser usado:** o efeito de cada posição no negativo.

## Comprovantes do ano (`/imposto/comprovantes`)

Os gastos do ano com saúde, educação e previdência, quais ainda estão sem comprovante e o zip com tudo.

---

# Dia a dia

## Finanças (`/financas`)

O mês fica escolhido no topo. As abas se dividem em **Dia a dia** e **Configurar**.

### Resumo

- Em contas, faturas de cartão e o que sobrou no mês, com uma frase que resume. Enquanto o mês não tem lançamento, mostra o que sobrou no mês passado.
- **Avisos para conferir:** todos num lugar só, com a quantidade. Cobrança repetida ou mais cara, gasto fora do padrão, fatura contando duas vezes, transferência entre suas contas, extrato faltando, quanto te devem e tarifas do ano. Toque para abrir.
- **Um gráfico por vez**, no seletor:
  - **Caminho:** de cada renda até o que ela pagou. Toque num nome e ele se abre: renda, categoria, subcategoria e lançamentos. O rastro em cima volta, e "Ver lançamentos" leva à lista já filtrada. A lista por escrito e a ordem das rendas ficam embaixo.
  - No Caminho, o dinheiro que alguém devolveu e você ligou a um gasto aparece como **Reembolsos**, apontando para o gasto que ele pagou, também no cartão. Ali o gasto aparece inteiro; nos totais do mês continua valendo só a sua parte.
  - **Cascata:** do que entrou, menos cada gasto, até o que sobrou.
  - **Categorias:** para onde foi cada real, no mês ou em 12 meses; gastos por categoria e subcategoria, em horas de trabalho se você quiser; essencial × escolha.
  - **Cartão, Pix e investido:** por onde saiu o dinheiro do mês, com o total do mês anterior ao lado: cartão de crédito (cada cartão com o banco, à vista e parcelas), Pix, transferência, boleto, débito, dinheiro, tarifas e impostos, e o que o banco não diz. Em **Ver e trocar a forma** você diz a forma de um lançamento ou de todos os daquela conta, e os próximos com o mesmo texto já vêm iguais; também dá na janela do lançamento, em **Forma de pagamento**. No cartão de crédito, a forma vem da conta. Ao lado, o que foi investido ou guardado (pela categoria fora dos totais, ou transferido para a conta da corretora) e o que voltou em resgates, que não contam como gasto.
  - **Contra o normal:** o ritmo do mês, dia a dia, e cada categoria contra a sua média.
  - **6 meses:** receitas e gastos mês a mês, com as médias.
- **Quanto dá para gastar por dia** até o fim do mês.
- **Contas:** o saldo de cada uma e a diferença para o banco. Toque para abrir.

### Saldo

- O saldo de cada conta, dia a dia, e os próximos dias em que pode faltar dinheiro.
- **Bate com o banco?** Mostra a diferença e as causas.
- Fechar e reabrir o mês.

### Lançamentos

- Lista ou tabela, com colunas à sua escolha, filtros guardados e busca.
- **Filtros:** período, entradas ou saídas, banco, conta, fonte (Open Finance, extrato, planilha ou à mão), categoria, subcategoria, pessoa, vínculo, forma de pagamento e valor.
- **Limpar vínculos do mês:** solta devoluções, transferências e de onde saiu o dinheiro, para você refazer. Nome, categoria, subcategoria e o resto ficam.
- **Todos, Para resolver, Lembretes e Por renda.**
- **Lembretes** (`?aba=lembretes`): os lançamentos que você quer rever (dividir, decidir, acompanhar), de qualquer mês, em "Para agora", "Mais adiante" e "Sem dia marcado". Cada um tem **Resolvido**, **Lembrar de novo** e **Abrir**. No dia marcado, aparece também em Pendências.
  - O lembrete se escreve na janela do lançamento, em **Lembrete e pessoas**, ou direto na tabela, na coluna Lembrete.
- **Pessoas ligadas:** na mesma parte da janela, marque quem tem a ver com o lançamento. Só marca: não divide nem cobra. Serve para a coluna Pessoas, o filtro e a busca. Para dividir ou cobrar, responda "paguei por alguém ou dividi" em "O que é este dinheiro?".
- **Por renda:** os totais do mês e uma linha por tipo de entrada (resgates, salário, rendimentos). Toque para ver cada entrada e o que ela pagou.
  - **Está certo** confere uma entrada; **Está tudo certo** confere o mês todo de uma vez.
  - **Escolher gastos** troca o que cada entrada pagou, e **Mudar a ordem** diz qual renda paga primeiro.
- Na **tabela**, os títulos ficam parados no alto e a descrição, à esquerda, e o **Abrir**, à direita, ficam no lugar enquanto você rola; as duas barras de rolagem ficam sempre na tela.
- **Gráficos do que está na lista** (Todos → **Ver gráficos**): seguem os filtros da tela.
  - **Comparar:** o gasto ou a renda por categoria (ou subcategoria, com uma categoria no filtro), loja ou pessoa, conta e forma de pagamento, ao lado do mês ou do ano de antes, com o que mais subiu e o que mais caiu. No mês que ainda corre, os dois lados vão só até o mesmo dia. Toque num nome para filtrar a lista por ele.
  - **Dia a dia** (ou mês a mês, no ano inteiro): os gastos, a renda ou **Os dois**, com quanto sobrou até ali.
  - Só conta a sua parte: transferências, dinheiro guardado e o que é de outra pessoa ficam de fora.
- **Escreva numa frase** (Novo lançamento): "mercado 120 ontem no pix", "tênis 300 em 3x no cartão", "recebi 200 dia 5". O app preenche nome, valor, data, conta, parcelas, forma de pagamento e a categoria que você usou da última vez. Se já houver um de mesmo valor em dias próximos, ele avisa. Nada é salvo até você conferir.
- **O que é este dinheiro?** É a pergunta da janela do lançamento, e só aparece o que serve para a resposta:
  - **Saída:** gasto meu; paguei por alguém ou dividi; paguei o que eu devia; foi para outra conta minha (guardei, investi); paguei a fatura do cartão.
  - **Entrada:** renda minha; devolução ou acerto; veio de outra conta minha (saque da corretora, resgate).
  - **Aplicação e resgate (RDB, CDB, caixinha):** em "Para onde foi?" ou "De onde veio?" escolha a categoria do investimento e, logo abaixo, a **subcategoria**. Dá para criar as duas ali mesmo. A aplicação e o resgate podem usar a mesma categoria: não contam como gasto nem renda. Se uma regra já arruma esses lançamentos, a janela oferece mudar a regra, e os próximos vêm certos.
  - Quando o dinheiro só mudou de conta, o app liga ao outro lado do extrato ou o cria, e nada conta como gasto nem renda.
- **Salvar e lançar outro:** o próximo já vem com a mesma conta, data e tipo.
- Cada lançamento aceita categoria, subcategoria, etiquetas, várias partes, quem deve, devoluções, comprovante e fatura.
- **De onde saiu o dinheiro:** as opções vêm separadas em renda principal (salário e pró-labore), lucros da empresa, resgates, outras entradas e rendimentos. Com mais de 8 entradas, a lista abre só com as 3 maiores de cada tipo, sem os rendimentos; a que você já escolheu aparece sempre, e **Mostrar todas** traz o resto. No automático, os rendimentos só pagam um gasto se faltar todo o resto: o app entende que você os reinveste.
- **Compra no cartão:** a janela mostra a **Dívida com o cartão**: em que fatura ela cai, quando vence e quanto falta pagar. A renda ou o resgate se escolhe na fatura inteira, em Cartões. Para uma compra só, use **Pagar só esta compra com outro dinheiro**.
- **Data de referência** (opcional): quando aconteceu de verdade. Aparece na linha, na tabela, na busca e no CSV, e não muda o mês em que conta.
- **Quem devia já pagou?** Em "Já me devolveram", toque em **Ligar** na entrada da pessoa: ela abate o que essa pessoa devia, que sai da lista. Pagou uns centavos a mais? São troco. Tirar a ligação devolve a dívida.
- **Nas devoluções**, além de procurar o que já está no app:
  - **Lançar a compra que falta** (ou a entrada, se o lançamento for um gasto): com data, conta ou cartão, categoria, quem devolveu e observação. Entra já ligada ao salvar. Se voltou só uma parte, o resto pode ficar a receber da pessoa.
  - **Separar só a compra** de uma fatura paga: a compra vira um lançamento dela e o pagamento passa a contar só o resto, sem contar duas vezes.
  - **Uma pessoa me devia**: marca o que falta receber, ou lança na hora e já liga.
- **Forma de pagamento:** também é uma coluna da tabela, que se troca ali mesmo, e um campo em Mudar vários.
- Mudar vários de uma vez, ligar lançamentos e ver o que mudou em cada um.
- **Recorrentes do mês:** lançar, pular ou mudar o valor.

### A receber e a pagar

- **Os dois lados:** quando há dívida dos dois lados, quanto te devem, quanto você deve e o que sobra, também por pessoa.
- Quem deve, quanto e quando cobrar, com mensagem pronta para copiar.
- **Mudar datas:** marque várias cobranças (todas, as de uma pessoa ou uma a uma) e dê a elas um novo dia de cobrar.
- **Se todos pagarem no dia de cobrar:** o saldo esperado depois de cada pagamento, já com as contas marcadas, ao lado de como ficaria se ninguém pagasse.
- Acerto de várias dívidas com um Pix só e divisões de sempre.
- O gasto ligado diz a conta ou, no cartão, também a fatura.
- **Você deve:** igual ao que te devem: total, desde quando, próximo a pagar e o total por pessoa. Cada dívida diz como você vai pagar (Pix, dinheiro, cartão, transferência ou outro) e tem **Lembrar de novo**. **Pagar tudo** quita as de uma pessoa com um Pix só. "Já paguei" liga ao Pix, ou marca como pago de outro jeito. Se pagou só uma parte, o resto continua na lista. O gasto conta uma vez só, no pagamento, e guarda o dia da compra.
- **Você deve aos cartões:** as faturas deste mês e do próximo que faltam pagar, com o vencimento. Não entram na soma com as pessoas.

### Orçamento

- Limite por categoria, por grupo e por etiqueta, com aviso de perto e de estourado.
- Passar orçamento de uma categoria para outra e desafios do mês.

### Cartões

- **O que paga esta fatura:** a renda ou o resgate que paga a fatura inteira, escolhido uma vez, na mesma lista curta do gasto. O que ele não cobrir segue a ordem das rendas; compra que chegar depois entra no automático.
- Fatura do mês, próximas 6 faturas, limite e "Pagar fatura".
- Conferir a fatura com o total do banco.
- **À vista ou parcelado?** e cashback, pontos e milhas.

### Previsão

- O previsto do mês e dos próximos 12 meses.
- **Quando as parcelas acabam:** cartão e dívidas mês a mês, os juros e quanto fica livre em cada data.
- Assinaturas com o custo por ano, gastos que voltam e o cofrinho dos gastos do ano.

### Dívidas

- Saldo, parcelas e juros de cada uma.
- **Qual dívida pagar primeiro?** Compara juros mais altos, a menor ou só as parcelas. Aparece com duas dívidas ou mais.
- **Vale adiantar?** Acabar antes, parcela menor ou investir o dinheiro.

### Tendências

- Calendário de gastos, categoria mês a mês e comparação com o ano passado.
- Renda × gasto, custos fixos, ritmo por dia da semana e a sua inflação contra o IPCA.

### Garantias

O que você comprou, até quando vale a garantia e a nota.

### Contas e categorias

- Contas com a etiqueta de origem: **Open Finance**, **arquivo** ou **manual**. A ligada ao banco não pode ser apagada por engano.
- Categorias, subcategorias e o que não conta nos totais.
- Cada categoria e subcategoria pronta diz **quando usar**, aqui, em "Subcategorias prontas" e no lançamento. O guia completo é [categorias.md](categorias.md).

### Importar extrato

OFX, CSV ou Excel, um ou vários, com prévia e "Desfazer".

### Bancos

Ligar bancos pelo Open Finance (Pluggy), ver a última leitura, desligar e comparar os investimentos do banco com os do app.

### Regras

Categoria automática pelo texto, com teste antes de valer. Aceita colar várias.

## Finanças: Investimentos e banco (`/financas/investimentos`)

Mostra, por mês, se o provento caiu, se o DARF saiu e se o dinheiro enviado à corretora virou investimento. O app acha pelo valor exato e pela data, e nada muda sem o seu OK.

## Finanças: Extrato por pessoa (`/financas/pessoas`)

O que cada pessoa com quem você divide gastou, pagou e ainda deve, para conferir junto ou mandar em PDF.

## Patrimônio (`/patrimonio`)

- **Patrimônio líquido:** investimentos, reserva e contas, menos as faturas, com a taxa de poupança.
- **Quanto dá para usar, e quando:** hoje, em poucos dias, sem prazo informado ou só no vencimento.
- **Teste de aperto:** renda menor, gastos maiores e queda da bolsa ao mesmo tempo. Diz por quantos meses o dinheiro aguenta e o que seria preciso vender.
- **Saúde financeira:** nota de 0 a 100, com o motivo de cada parte.
- Mês a mês, metas de patrimônio e de renda passiva, "Você há um ano" e FGTS.

## Patrimônio: Objetivos (`/objetivos`)

Nome, valor e prazo, com o progresso e quanto guardar por mês. A meta pode acompanhar:

- **O que você guardou**, informado por você, ou o saldo de uma conta ou caixinha.
- **O valor de um ativo** ou **tudo de Renda fixa e outros**: quanto falta e quando chega no ritmo do último ano.
- **O gasto de uma categoria:** o alvo é um limite por mês, comparado com a média dos últimos 3 meses fechados.

No fim da tela ficam as metas de patrimônio e de renda passiva, as mesmas da tela Patrimônio, também com a data no ritmo atual. O ritmo olha só para o que já aconteceu: não é promessa.

## Pendências (`/pendencias`)

Tudo o que espera uma resposta sua, com o botão para resolver. Inclui o que passou do limite de concentração que você definiu.

## Pendências: Tudo em dia? (`/em-dia`)

A última leitura de cada fonte e o que fazer com a que parou.

## Agenda (`/agenda`)

- Vencidos e próximos 60 dias: DARF, faturas, proventos, vencimentos e contas.
- Datas do ano e arquivo para o calendário do celular.

## Patrimônio: Inflação (`/inflacao`)

Quanto os preços subiram de verdade, em três medidas.

- **No país (IPCA):** 12 meses e último mês, com cada grupo: alimentação, habitação, transportes, saúde e os outros. Vem do IBGE, uma vez por dia.
- **No seu bolso:** a mesma alta de cada grupo, com o peso dos **seus** gastos em Finanças no lugar do peso da família média. Funciona a partir de um mês com gastos.
- **Sua cesta:** escolha de 10 a 20 produtos que você sempre compra e anote o preço uma vez por mês. Como os produtos não mudam, a diferença é só preço. Mostra quanto a cesta subiu, quanto custa por mês e a mudança de cada produto.
- É diferente de "Sua inflação", em Finanças → Tendências, que mostra quanto o seu **gasto** mudou, mesmo por ter comprado mais.

## Resumos: Fechamento do mês (`/fechamento`)

- Investimentos, proventos, dinheiro do dia a dia, maiores gastos e imposto do mês.
- **Do salário ao investimento**, "Foi um mês comum?" e para onde vai o que sobrou.
- Lista do que conferir antes. Imprime ou salva em PDF.

## Resumos: Resumo da semana (`/resumo`)

Ganho, proventos e gastos dos últimos 7 dias, e o que vem nos próximos 7.

## Resumos: Revisão do trimestre (`/revisao`)

Seis passos com os números, o atalho e a marca "Conferi".

## Resumos: Relatório anual (`/relatorio-anual`)

O ano inteiro: início, dinheiro novo, resultado e fim, em números e em gráfico. Traz proventos, imposto, Finanças do ano e PDF.

---

# Conta e outros

## Carteiras (`/carteiras`)

Criar, renomear, usar, tornar principal e apagar. O imposto segue a carteira principal.

## Família (`/familia`)

- Compartilhar uma carteira só para ver, e ver as que compartilharam com você.
- Somar os investimentos da família.

## Relatório do mês (`/familia/relatorio`)

O mês resumido para ler com a família, imprimir ou guardar em PDF.

## Folha para a família (`/familia/folha`)

Onde está cada conta e investimento, para imprimir. Tem linhas para completar à mão: contatos, testamento, seguro e data da revisão. Não tem nenhuma senha.

## Glossário (`/glossario`)

O que cada termo quer dizer.

## Lixeira (`/lixeira`)

O que você apagou nos últimos 30 dias, para pôr de volta.

## Mais (`/mais`)

O menu completo no celular.

## Conta e privacidade (`/conta`)

- **Segurança:** duas etapas, chaves de acesso, senha, aparelhos e atividade.
- **Mostrar só o essencial** (em Este aparelho): tira do topo das telas as abas de análise fina. "Ir para…" continua achando todas.
- **Este aparelho:** tema, tela inicial, valores ocultos ao abrir, sair sozinho, instalar no celular e avisos.
- **Meus dados:** baixar tudo ou apagar a conta.

## Administração (`/administracao`)

Só para quem cuida do servidor: saúde, backup, requisições, fontes e tarefas, pessoas, convites e acessos.

## Redefinir senha (`/redefinir-senha`)

Abre pelo link enviado por quem administra.

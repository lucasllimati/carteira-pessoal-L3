# Ideias e concorrentes (2026-12-05)

Levantamento para escolher as próximas entregas: o que o projeto já tem, o que apps parecidos oferecem e o que vale trazer.

## Como ler as fontes

Pesquisa na web em 2026-12-05. Boa parte vem de blogs comparativos, páginas de loja e sites de afiliados: serve para achar ideias, não para afirmar preço ou recurso. Antes de decidir por causa de um concorrente, conferir no site dele.

| App | O que apareceu | Fonte |
|---|---|---|
| Gorila | Integração com a B3, rentabilidade, várias carteiras, assistente de IA sobre a carteira | [Investidor10](https://investidor10.com.br/conteudo/melhores-apps-investimentos/), [Play Store](https://play.google.com/store/apps/details?id=br.com.gorilainvest.mobileapp&hl=en_US) |
| Kinvo | Conexão com B3 e corretoras, metas, benchmarks, valor protegido pelo FGC; avaliação de loja relata ordens duplicadas na importação | [Bora Investir (B3)](https://borainvestir.b3.com.br/objetivos-financeiros/investir-melhor/organize-seus-investimentos-4-apps-que-consolidam-sua-carteira/), [App Store](https://apps.apple.com/br/app/kinvo-otimize-investimentos/id1327335329) |
| Investidor10 | Alertas de preço, IR e DARF, projeção de dividendos, rankings, análise automática | [Página de assinatura](https://investidor10.com.br/pro/) |
| Grana, myProfit | IR da bolsa automático e DARF, com integração à B3 | [Bora Investir](https://borainvestir.b3.com.br/noticias/imposto-de-renda/imposto-de-renda-2026-8-aplicativos-que-podem-salvar-sua-declaracao-na-reta-final/) |
| Mobills, Organizze | Orçamento, metas, gráficos; Organizze com Open Finance e uso por casais | [Serasa](https://www.serasa.com.br/score/blog/opcoes-de-aplicativo-para-controle-financeiro/), [TechTudo](https://www.techtudo.com.br/listas/2026/01/10-apps-de-controle-financeiro-para-cuidar-melhor-do-dinheiro-em-2026-edapps.ghtml) |
| Monarch, YNAB, Copilot | Assinaturas, patrimônio, previsão, uso em família, assistente de IA, leitura de recibos | [Monarch](https://www.monarch.com/blog/winter-release), [YNAB](https://www.ynab.com/category/features), [WalletHub](https://wallethub.com/edu/b/ynab-vs-monarch-vs-copilot-vs-wallethub/150687) |
| Sharesight | Calendário de proventos passados e futuros, comparação com índices escolhidos | [Sharesight 2025](https://www.sharesight.com/blog/every-feature-sharesight-released-2025/) |

## O que o projeto já cobre

Carteira (B3, notas SINACOR, CSV, manual), preço médio, proventos (manual, extrato e anúncios), IR mensal com DARF e IRPF, rentabilidade contra CDI, IPCA e Ibovespa, número mágico e metas, plano de aporte, Finanças (OFX, categorias, regras, cartões, orçamento, previsão, assinaturas pelo histórico), reserva, família em modo leitura, 2FA, backup cifrado e agenda com arquivo de calendário.

## Ideias, em ordem sugerida

| # | Ideia | O que resolve | Tamanho | Depende de |
|---|---|---|---|---|
| 1 | **Conferência com a posição da B3**: importar o Excel de Posição e apontar onde a quantidade calculada difere | Confiança nos números; acha evento corporativo ou nota faltando | Médio | Um arquivo de exemplo anonimizado |
| 2 | **Renda fixa com vencimento e indexador** (CDB, LCI/LCA, Tesouro), com os vencimentos na Agenda | Saber quando o dinheiro volta e quanto deve valer | Grande | Modelo novo; regras de cada indexador |
| 3 | **Cobertura do FGC por instituição** — **feito** | Ver o que passa do limite em cada banco | Pequeno | Conferir a regra e os produtos cobertos no regulamento do FGC |
| 4 | **Objetivos com nome e prazo** (viagem, carro, entrada do imóvel) ligados a contas ou investimentos | Hoje há só meta de patrimônio e de renda passiva | Médio | Nada |
| 5 | **Mais índices de comparação** (IFIX, S&P 500, dólar) — **feito em parte**: dólar e S&P 500; falta o IFIX, sem série validada | Comparar FIIs e exterior com o índice certo | Pequeno a médio | Fonte pública de cada série |
| 6 | **Etiquetas e conciliação** nos lançamentos | Juntar gastos de um evento e conferir o saldo com o banco | Médio | Nada |
| 7 | **Despesas dedutíveis do IR com comprovantes anexados** | Juntar saúde e educação ao longo do ano | Médio | Regra fiscal com fonte legal; arquivos cifrados |
| 8 | **Exterior no IR (Lei 14.754)** e câmbio pela PTAX | Fechar a declaração de quem investe fora | Grande | Casos documentados e validação fiscal |
| 9 | **Acesso fora de casa** (Cloudflare Tunnel com Access), depois **notificações** e **passkeys** | Usar no celular em qualquer lugar | Médio | Sua conta e um domínio |
| 10 | **Open Finance (Pluggy)** | Extratos sem baixar arquivo | Grande | Adiado por você; custo e consentimento |
| 11 | **Assistente que responde sobre a carteira** | O que Gorila e Monarch destacam | Médio | Escolha do provedor e consentimento: dados sairiam do computador |
| 12 | **Foto de recibo vira lançamento** | Menos digitação no dia a dia | Grande | Leitura no próprio computador ou consentimento |

## Novas sugestões (segunda rodada, 2026-12-05)

Saíram da leitura do próprio projeto, não de pesquisa nova em concorrentes.

| # | Ideia | O que resolve | Tamanho | Depende de |
|---|---|---|---|---|
| 13 | **Alerta de concentração**: limite por ativo e por classe, com aviso na Visão geral | Perceber quando um ativo ficou grande demais | Pequeno | Os limites são seus |
| 14 | **Evolução do patrimônio total mês a mês** (investimentos, contas e dívidas de cartão) | Ver se o patrimônio cresce, não só a carteira | Médio | Histórico de saldos e de cotações |
| 15 | **Aviso de backup atrasado** na tela inicial | Não descobrir a falta de cópia só quando precisar | Pequeno | Registrar a data do último backup |
| 16 | **Pacote para o contador**: um arquivo com o relatório do IRPF, os DARFs e os proventos do ano | Entregar tudo de uma vez | Médio | Nada |
| 17 | **Importar extrato de corretora do exterior** (Avenue, Nomad e outras) em CSV | Menos digitação para quem investe fora | Médio | Um arquivo de exemplo anonimizado |
| 18 | **Simulador de independência financeira**: aporte mensal, retorno real e renda desejada | Responder "quando chego lá?" | Médio | As premissas são suas e aparecem na tela |
| 19 | **Revisão do mês em uma tela**: aportes, proventos, gastos, metas e imposto | Um ritual de fechamento em 5 minutos | Pequeno a médio | Nada |

## Ordem de implementação

1. Feitos nesta rodada: 3 (FGC) e 5 (dólar e S&P 500).
2. Em seguida, sem depender de você: 4 (objetivos com nome e prazo), 13 (concentração), 15 (backup), 6 (etiquetas e conciliação) e 2 (renda fixa com vencimento).
3. Esperam um arquivo seu anonimizado: 1 (posição da B3) e 17 (exterior).
4. Esperam decisão ou conta sua: 9, 10 e 11.

# Revisão geral de 2026-12-23

Pedida pelo dono depois do PR #490: tudo o que falta (classificado), revisão de funcionalidades, telas, análise de dados e concorrentes, mais ideias, e como pôr o app na web sem custo e com segurança.

Rodaram cinco papéis, todos só leram o código (o app não foi executado; o Docker está desligado): UX/UI, analista de dados, consultor de investimentos, usuário final e auditor de segurança (prontidão para a web). Não repete o que as revisões de [2026-12-14](2026-12-14-revisao-geral.md) e [2026-12-07](2026-12-07-revisao-projeto.md) já fecharam. Os achados de gravidade alta foram conferidos no código antes de entrar aqui: não existe `error.tsx`, o plano de compra não olha o limite por ativo, o selo "abaixo do PM" é verde, o `BackupNotice` mostra o comando do administrador a qualquer pessoa, a média por mês de proventos divide sempre por 12, entrada sem categoria vira receita, não há comando de administrador para desligar o 2FA e a sessão dura 30 dias fixos.

Legenda. **Gravidade:** alta, média ou baixa. **Esforço:** P (até meio dia), M (um PR), G (vários PRs ou decisão de modelo). **Quem:** UX = telas, DA = análise de dados, C = consultor, U = usuário final, SEG = segurança.

Os concorrentes abaixo vêm do conhecimento do consultor e de uma pesquisa curta na web; confira os planos e preços nas páginas oficiais antes de decidir algo por eles.

## 1. O que falta, classificado

### 1.1 Pedidos seus que seguem abertos

| # | Pedido | Situação | Próximo passo |
| --- | --- | --- | --- |
| P1 | Excluir evento importado (a Subscrição da BBAS3) | PR #490 com o CI verde, aguardando o merge | `pnpm sync` depois do merge |
| P2 | Importar a partir de uma data (antes da data fica como está; depois compara com o que já existe e avisa as inconsistências) | Não começou. Proposta minha, a confirmar: data de corte na importação, linhas anteriores ignoradas, o resto comparado sem duplicar, venda sem compra e posição negativa viram aviso | PR separado |
| P3 | Achar por que o importador gerou as duas subscrições de +166 e o par Venda 21/08 e Compra 22/08 da BBAS3 | Precisa das linhas da Movimentação entre 29/05 e 27/08/2025 (tipo, quantidade, data e preço; sem dado pessoal) | Você me passa as linhas |
| P4 | Pôr o app na web, sem custo, com segurança | Plano na seção 4; o pré-voo de segurança está em 4.3 | Decidir o caminho (4.2) |
| P5 | Revisão geral, concorrentes e ideias | Este documento | Você escolhe o que entra primeiro |

### 1.2 Só você consegue destravar

Está em [2026-12-07-pendencias.md](2026-12-07-pendencias.md): M1 a M9 (texto oficial do IRPF do aluguel, arquivo "Posição" da B3, CSV de corretora estrangeira, fonte fiscal dos recibos, casos reais de IR no exterior, domínio e HTTPS no Cloudflare, chaves do Pluggy, série do IFIX, nota de aluguel real), a dúvida fiscal 23 e o token da brapi. Também dependem de você: ligar o Docker para rodar o teste ponta a ponta e o QA no navegador com a API de verdade (os QAs recentes usaram a API simulada), e decidir a aceitação do `pillow` no `pip-audit`, que vence em 2027-01-21.

### 1.3 Essencial: antes de abrir para a família e para a web

| # | Achado | Quem | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| E1 | Não existe `error.tsx` nem `global-error.tsx`: um erro de renderização derruba a página, com o menu junto, na tela padrão do Next em inglês (`app/layout.tsx:39-59`). | UX | alta | P | Criar os dois, em pt-BR, com "Tentar de novo" e link para a Visão geral. |
| E2 | Pré-voo de segurança para expor na web. | SEG | alta | M | Seção 4.3. |
| E3 | Perder o celular com 2FA ligado **e** não ter guardado os códigos de recuperação (o app gera 10, de uso único, ao ligar) não tem saída: o runbook manda "pedir ao dono" e o `admin.py` não tem comando para desligar o 2FA. **Segundo plano por decisão do dono (2026-12-23): fica para quando ele testar no celular; detalhe em C1 de [`2026-12-07-pendencias.md`](2026-12-07-pendencias.md).** | U | alta | M | `admin disable-2fa <e-mail>` com registro na atividade da conta, e aviso ao ligar: "sem o celular e sem os códigos você perde o acesso". |
| E4 | Privacidade na web: a sessão dura 30 dias fixos (`application/auth.py:19`), não há saída por inatividade, "ocultar valores" começa visível e não há lista de aparelhos conectados. | U | alta | M | Sair após X minutos parado (opção), "abrir sempre com valores ocultos" e "Aparelhos conectados" com o último uso. |
| E5 | O convite não ensina: o runbook termina no link, sem mensagem pronta, e os passos de instalar no celular só existem no doc técnico (que ainda diz "só funciona no localhost"). | U | alta | P | Modelo de mensagem do convite (instalar, senha de 12+ caracteres, ligar a verificação) e cartão "Instalar no celular" em Conta. |
| E6 | `BackupNotice` mostra a qualquer pessoa o comando `uv run python -m carteira.admin backup` e "Quem cuida do computador". Na web isso vaza detalhe interno para a família. | UX | média | P | Mostrar só ao administrador (a API diz); para os outros, nada. |
| E7 | Os três motores de "o que comprar" ignoram o limite de concentração por ativo, e "abaixo do PM" aparece em verde como oportunidade e ordena a lista (ancora no seu custo). Só a Visão geral avisa do limite; "Comprar para rebalancear" e "Oportunidades" não têm aviso próprio de "não é recomendação". | C | alta | P | Aplicar `limits.asset` e o teto nos três, selo neutro ("abaixo do que você pagou"), destacar só teto e faixa de preço, aviso nos três lugares. |
| E8 | "Atividade recente", a ferramenta de confiança, mostra códigos crus (`finance.transaction_created`, `password.changed`) e "sessão(ões)". | U | média | P | Rótulos em pt-BR e plural por `count()`. |
| E9 | A tela diz "servidor da sua família" e "descrições cifradas", o que soa como "nem o dono vê"; quem administra guarda a chave e pode, em tese, abrir. | U | média | P | Frase honesta no cadastro e em Conta: "quem administra guarda a chave e pode abrir os dados; você vê tudo o que foi feito em Atividade". |
| E10 | Nada leva a pessoa a ligar 2FA ou passkey logo após criar a conta (ficam no fim de Conta). "Passkey" é palavra em inglês, e o texto culpa o navegador quando falta `WEBAUTHN_RP_ID` no servidor. | U | média | M | Faixa "Proteja sua conta (2 min)" na primeira entrada, segurança no topo de Conta, "chave de acesso (digital, rosto ou PIN)". |

### 1.4 Números e definições a corrigir (análise de dados)

| # | Achado | Arquivo:linha | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| D1 | "Média por mês" de proventos divide sempre por 12, mesmo com 5 meses de histórico; "Proventos cobrem" e a meta de renda passiva herdam o erro. | `domain/income.py:155`; `app/overview.tsx:545-590` | média | P | Dividir pelos meses com histórico (máx. 12) e mostrar "N de 12 meses". |
| D2 | Provento estimado com data passada entra em "recebido" (12 meses, média, DY, ano a ano); só o Fechamento separa. | `application/income.py:181,196` | média | P | "dos quais R$ X estimados" em Proventos e na Visão geral. |
| D3 | Estorno sem categoria vira receita (entrada sem categoria = receita), inflando receita, taxa de poupança e o Fechamento. | `application/finance/summary.py:85-92` | média | P/M | Entrada sem categoria em cartão = estorno, ou sugerir "Estorno". |
| D4 | O saldo projetado do mês corrente conta duas vezes: parte do saldo de hoje e soma o mês cheio. | `application/finance/forecasts.py:259-283` | média | P | No mês corrente, usar só o que falta (média − realizado). |
| D5 | "Por ativo" pesa sobre a bolsa e "Por classe" sobre bolsa + renda fixa; os limites repetem a mistura. | `app/overview.tsx:419-448`; `lib/concentration.ts:39-46` | média | P | `wholeWeight` nos dois e rótulo da base. |
| D6 | O mesmo número com três nomes ("Investido hoje" = mercado, "Custo na bolsa", "Investido" = custo em Posições, "Valor aplicado" em Análise e Ativo). | `app/overview.tsx:290,354`; `positions-view.tsx:304` | alta | P | "Valor aplicado (custo)" em todo lugar e registrar em `textos-da-interface.md`. |
| D7 | "Exterior" tem três regras (região, distribuição, exposição ao dólar). | `lib/region.ts`; `lib/distribution.ts:91-100`; `lib/dollar-exposure.ts` | média | M | Uma regra, com a opção "olhar através" (BDR, IVVB11). |
| D8 | Dois "aportes do mês" (Simulador e Fechamento só bolsa; Metas bolsa + renda fixa). | `domain/portfolio/history.py:114-123`; `lib/pace.ts` | média | M | Um "aporte total" com quebra por destino. |
| D9 | Fechamento compara mês parcial com mês cheio ("gastou X a mais") e "guardou X%" do mês em curso não avisa; a "Bolsa" do Fechamento é só BRL e a da Visão geral é combinada. | `lib/month-close.ts:154-161`; `fechamento/month-performance.tsx:21` | média | P | Sem comparação nem taxa em mês parcial; mesmo parâmetro `combined`. |
| D10 | A ponte do Patrimônio perde a reserva; o histórico é só BRL, só 12 meses e com a bolsa pelo custo. | `application/net_worth.py:19,49-53` | média | P | Linha "Reserva" na ponte e aviso de que o dólar fica fora. |
| D11 | Renda fixa no "Investido hoje" = último saldo informado, bruto de IR, válido até 35 dias (cotações: 7). | `domain/holdings.py:183` | média | M | "saldo de DD/MM" no Hero e "pela curva, líquido". |
| D12 | DY e YoC "a.a." usam o valor de hoje: quem aportou no ano vê menos, quem vendeu parte vê mais. A projeção de 12 meses repete o R$ do mesmo mês do ano passado, usa o MAIOR entre anunciado e repetição e ignora as cotas novas. | `proventos/income-view.tsx:272-277`; `domain/income.py:227-243` | média | M | Provento por cota 12m × cotas de hoje, só recorrentes, com faixa mínima e máxima. |
| D13 | Bazin com 6% fixo e sem edição; posição com menos de 12 meses gera teto baixo sem aviso e dividendo extraordinário infla o teto. | `domain/portfolio/metrics.py:20`; `ceiling-form.tsx:79-88` | média | P | "Baseado em N meses", yield editável e o CDI ao lado. |
| D14 | Posições com custo a informar (bonificação sem custo) entram nos totais, no ganho e nos rankings com custo subestimado; só há selo por ativo. | `domain/portfolio/valuation.py:44-47` | baixa-média | P | Nota "inclui N ativos com custo a informar". |
| D15 | A lista de acompanhamento não tem `quote_as_of`: o alerta "abaixo do teto" e as Oportunidades nunca marcam cotação velha. | `lib/api.ts:1457-1466`; `lib/alerts.ts:67-74` | média | P | Expor `as_of` e carimbar as cotações no Hero. |
| D16 | Faixa de preço só confere o começo da janela, não buraco no meio. | `domain/portfolio/price_range.py:69-94` | baixa-média | P | Recusar janela com poucos pregões (< 70% do esperado). |
| D17 | Os "ganhos" (Hero, cascata, período) não fecham entre si e não há teste de invariância. | `domain/portfolio/returns.py:142,248-253` | média | M | Teste: Σ ganho mensal = resultado + lucro nas vendas + proventos, e legenda "por que difere". |
| D18 | Médias de Finanças contam "meses com movimento" sem saber se o extrato do mês está completo. | `application/finance/summary.py:288-313` | média | M | Mapa de cobertura conta × mês e marca "mês incompleto". |
| D19 | Amortização e incorporação não são tratadas: a queda aparece como perda no TWR e na faixa. | `domain/README.md` ("Ainda não coberto") | média | G | Evento "amortização" no ledger, ou ao menos aviso em FII. |

### 1.5 Telas e usabilidade (melhorias)

| # | Achado | Quem | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| T1 | Visão geral no celular empilha DARF, avisos, primeiros passos e frase acima do número principal; "Para fazer" é o 11º cartão. Há 4 blocos de "como está o mercado" e 3 de "o que fazer com o aporte". | UX | média | P/M | Hero primeiro e uma linha "N pendências"; juntar os 3 cartões de ação em abas. |
| T2 | Cabeçalho em 360 px: busca, carteira, olho e avatar são 4 botões só de ícone e o título some; o avatar vira oval. | UX | média | P | Tirar o avatar no celular e esconder o seletor com 1 carteira. |
| T3 | Barra lateral com 11 itens + 4 no rodapé; "Importar investimentos" é só aba escondida; "Dia a dia" mistura investimento e Finanças. | UX | média | M | "Resumos" (Semana, Mês, Ano), destino visível para Importar. |
| T4 | "Meta" tem 7 sentidos (número mágico, peso-alvo, exterior, patrimônio, renda, objetivos, plano de aporte). | UX | média | M | Renomear a aba para "Número mágico" e o botão para "Peso-alvo"; central de metas. |
| T5 | Finanças tem 8 abas (uso diário + configuração) e o papel `tab` não tem `aria-controls`/`tabpanel`. | UX | média | M | "Dia a dia" e "Configurar"; completar o ARIA. |
| T6 | Menu de mais de 30 telas para quem só quer orçamento; a primeira tela destaca "Importar da B3". | U | média | M | Escolha "Só gastos / Gastos e investimentos" na primeira entrada. |
| T7 | Primeira conta pede "saldo no começo do dia". | U | média | M | "Quanto tem na conta agora?" com "Não sei, começar do zero". |
| T8 | Importar no celular: "Arraste o arquivo" não serve em toque, o passo a passo vem depois do envio, e o OFX quase nenhum app do banco exporta. | U, UX | média | P/M | "Toque para escolher", passos recolhidos antes do envio, lançar à mão como caminho principal no celular. |
| T9 | Apagar lançamento diz que "reimportar não traz de volta" sem dizer que "Trazer de volta" existe; apagar comprovante é imediato. | U, UX | média | P | Uma frase de como recuperar e `useConfirm` no comprovante. |
| T10 | `ColumnChart`: 12 tab stops por gráfico, colunas de ~18 px no celular (< 24 px da WCAG 2.5.8) e sem tratamento para alto contraste. | UX | média | M | Um só Tab com setas, 6 colunas no celular, `forced-colors`. |
| T11 | Tabelas largas rolam de lado sem coluna fixa nem pista; `SectionTabs` rola sem indício (Análise: "Simulador" escondido). | UX | média | M | `ScrollTable` com 1ª coluna fixa e esmaecido; encurtar rótulos. |
| T12 | Glossário com 29 termos e ~12 "?" nas telas; faltam "preço médio", "preço teto", "número mágico", "Bazin", "ano-calendário", "Bens e Direitos". | UX, U | média | P | `TermHint` nesses rótulos e link "Glossário" no menu. |
| T13 | Padrão visual menos único que o README diz: ~27 cartões feitos à mão passam pela guarda, `CHIP` definido 4×, 3 seletores segmentados. | UX | média | M | Fechar o buraco do teste, `CHIP` em `ui.ts`, componente `Segmented`. |
| T14 | Compartilhar com a família grava na hora (erro de digitação entrega a carteira a outra conta); primeiros passos de Finanças valem para o navegador todo; "Sair" fica dentro de Mais. | U | baixa | P | Confirmar o e-mail, separar por pessoa, atalho "Sair". |
| T15 | "Hoje no mercado" ordena por \|%\|, não pelo impacto em reais. | UX | baixa | P | Ordenar por `day_change` em reais. |
| T16 | PWA: manifesto bom, mas `theme_color` fixo no claro, sem `shortcuts`/`categories`, sem guia de instalar. | UX | baixa | P | `shortcuts` (Adicionar gasto, Agenda) e cartão "Usar no celular". |

### 1.6 Otimização e qualidade técnica

| # | Item | Esf. |
| --- | --- | --- |
| O1 | `_import_statement` ainda passa de 100 linhas: extrair `_restore_lines` (devolve o que foi liberado) e deixar a função só com a ordem dos passos. | M |
| O2 | Três `existing_keys` quase idênticos (negociação, provento, evento): um helper em `_PortfolioScoped`. | P |
| O3 | Teste de integração do e2e real (`scripts/e2e`) com isolamento entre pessoas e "ocultar valores"; hoje só roda com o Docker ligado. | G |
| O4 | Atualizar imagens e dependências com uma rotina (Dependabot/Renovate) e o aceite do `pillow` até 2027-01-21. | P |
| O5 | Perfil de consulta das telas pesadas com `sql-review` quando houver anos de dados (Visão geral, Patrimônio, Fechamento). | M |
| O6 | Comparação entre fontes para eventos (hoje só negociações): evita duplicar um evento lançado à mão e depois "trazido de volta". | M |
| O7 | Amortização/incorporação no ledger (D19). | G |

### 1.7 Ideias novas (gráficos e funcionalidades)

Juntei as do consultor, do analista de dados e do UX, sem repetir. Esforço entre parênteses.

#### Para decidir a compra

- DY por ativo e provento por cota por ano, com a linha do IPCA, para separar crescimento de aporte (P/M). Dados já existem.
- Cartão "candidato a compra" para a lista de acompanhamento: DY, provento por cota por ano, Bazin, faixa de preço e o peso depois da compra contra o seu limite (M). Fonte: o adaptador do Yahoo, só com os códigos e com opt-in.
- P/VP dos FIIs e dispersão P/VP × DY com a carteira destacada (M/G); a CVM `inf_mensal_fii` já é lida para a gestora, conferir se traz patrimônio e cotas.
- Alerta de corte de provento: último pagamento X% abaixo da média de 12 meses (P).
- Controle "e se o provento cair Y%" ou "a bolsa cair X%" sobre a posição de hoje (M).
- IFIX/IDIV como referência (M8).

#### Para entender o resultado

- Retorno próprio (XIRR) ao lado do TWR (M).
- "E se cada aporte tivesse ido ao CDI?", em reais, e coluna "desde a compra" no histórico do ativo (M, P/M).
- Risco: volatilidade anualizada, beta e correlação com Ibovespa, CDI e dólar, dispersão risco × retorno (M) e gráfico "debaixo d'água" (drawdown ao longo do tempo, P; o dado já está em `points`).
- Patrimônio líquido a mercado mês a mês, empilhado (bolsa, renda fixa, reserva, contas, menos cartões), com aportes acumulados (M).
- Patrimônio líquido de IR: "se eu resgatasse tudo hoje" com 15%/20% na bolsa e a tabela regressiva na renda fixa (M/G).
- Concentração por emissor (ITUB3 + ITUB4) com HHI e top-5, e exposição a moeda e região com os três critérios lado a lado (M).

#### Para o dia a dia

- Cobertura da renda passiva: renda 12m ÷ gasto médio, com marcos de 25/50/100% e "meses de independência" (P/M).
- Cascata do mês (entrou, gastou por grupo, sobrou, aportou) em Finanças e no Fechamento (M).
- Mapa de cobertura dos extratos (conta × mês) para saber se o mês está completo (P/M).
- Agenda em grade mensal com pontos por dia (DARF, fatura, provento) (M).
- "Aporte do mês": barra "aportado R$ X de R$ Y planejado" no Hero (P/M).
- "O que pede atenção": uma lista única e ordenada (DARF vencido, fatura, backup, lançamento estranho, cotação parada) no topo da Visão geral (M).
- Selo "atualizado há X" para cotação, câmbio e extrato (P).
- Impacto do dia em reais por ativo, em barras divergentes (P).
- Central de Metas com todas as metas e o progresso numa tela (M).

## 2. Top 10 sugerido

| # | O quê | Por quê |
| --- | --- | --- |
| 1 | E1 `error.tsx` e `global-error.tsx` | Um erro hoje derruba a tela inteira; na web com a família vai acontecer. |
| 2 | E2 pré-voo de segurança (4.3) | Dado real na internet. |
| 3 | E4 acesso: sair por inatividade, abrir oculto, aparelhos conectados (o `admin disable-2fa`, E3, fica para o teste no celular) | A sessão de 30 dias sem inatividade é frouxa para a web. |
| 4 | E5 + E10 convite que ensina, instalar no celular, proteger a conta | É o que faz a família usar. |
| 5 | E7 planos de compra respeitam o limite por ativo e selo "abaixo do PM" neutro | O app hoje pode induzir a comprar mais do que o seu próprio limite. |
| 6 | P2 importar a partir de uma data | Pedido seu. |
| 7 | D6 + D5 um nome e uma base para "investido" e para os pesos | As telas se contradizem. |
| 8 | D1 + D2 + D3 + D4 médias de proventos e Finanças certas | Números que o dono confere de cabeça. |
| 9 | XIRR, risco, drawdown e o custo de oportunidade contra o CDI | Responde "estou indo bem?" além do TWR. |
| 10 | DY por ativo, provento por cota por ano e P/VP dos FIIs | Falta a decisão do ativo que ainda vai comprar. |

## 3. Concorrentes

Do conhecimento do consultor (não verificado) e de uma pesquisa curta: Investidor10 foca controle e análise da carteira, proventos, metas, alertas e rankings, e não opera ativos; o Dividendos tem calendário de proventos; o Rico é multicorretora; Kinvo, Status Invest, Gorila, Mobills/Organizze, Sharesight e as opções de código aberto (Ghostfolio, Portfolio Performance, Wealthfolio) fazem partes do que este app faz.

| Onde o app é melhor | Onde os concorrentes têm mais |
| --- | --- |
| IR, DARF e IRPF no mesmo ledger (day trade, exterior pela Lei 14.754, JCP, avisos da Lei 15.270, ficha por ativo e pacote do contador). Os concorrentes tratam o imposto à parte. | Indicadores fundamentalistas e rankings (P/L, P/VP, ROE, DY por ativo), que ajudam a achar o ativo que ainda não se tem. |
| Provento conciliado com a posição na data com e conferido com o Yahoo. | Consolidação automática por Open Finance (depende de M7 aqui). |
| Metas próprias: número mágico em níveis, preço teto, atual × meta, faixa de preço 30/60/90/120. | Aplicativo nativo com notificações (aqui, PWA; push depende de M6). |
| Rentabilidade ponderada no tempo, em reais com a PTAX, contra CDI, IPCA, Ibovespa, dólar e S&P. | Comparação com a carteira de outros investidores e notícias. |
| Privacidade: só os códigos saem, ocultar valores esconde até as proporções, exportação LGPD, família só leitura; finanças, carteira e reserva no mesmo app. | Marca, suporte e escala. |

Risco que o consultor aponta: o app mede o que a pessoa já tem e quase nada do ativo que ainda vai comprar, e três telas sugerem "o que comprar" por critérios diferentes (E7).

## 4. Ida para a web sem custo e com segurança

### 4.1 O GitHub não roda o app

O repositório é público: serve para o código, nunca para dado. O GitHub Pages hospeda só página estática, e o app tem API (FastAPI) e banco (Postgres). O GitHub Actions não é um servidor (cada execução é temporária) e o Codespaces também é efêmero. Dados e a chave mestra **nunca** podem ir para o repositório. O que o GitHub faz bem aqui já está em uso: o CI, o gitleaks e o scan de segredos.

### 4.2 Três caminhos

| | A. Seu computador + Cloudflare Tunnel e Access | B. Seu computador + Tailscale | C. Camada gratuita de nuvem |
| --- | --- | --- | --- |
| Custo | Túnel e Access são grátis (Access até 50 pessoas). **Falta um domínio**, que não é grátis (uns US$ 10 por ano). | Grátis no plano pessoal (a página de abril/2026 fala em até 6 usuários, uso não comercial). Sem domínio. | Grátis com limites. |
| Onde ficam os dados e a chave mestra | No seu computador. | No seu computador. | Num terceiro (banco e chave na nuvem). |
| Superfície exposta | Nenhuma porta aberta; o Access pede login antes do app. | Nenhuma: só quem está na rede privada entra. | Endereço público do provedor. |
| A família | Abre um endereço e entra (Access + login do app). | Instala o Tailscale no celular e aceita o convite. | Abre um endereço. |
| Disponibilidade | Só com o computador ligado. | Só com o computador ligado. | Render grátis dorme em 15 min e o Postgres grátis expira em 30 dias; Neon grátis tem 1 GB e escala a zero; Fly.io não tem mais plano grátis permanente; a regra do Oracle Always Free mudou em 2026 e os relatos divergem. |
| Push e instalar como app | Precisa de HTTPS: o Cloudflare dá. | HTTPS no `ts.net` por MagicDNS (confirmar no plano grátis). | Dá. |
| Veredito | **Recomendado** (é o que o ADR 0001 já previa). | **Melhor opção 100% grátis**, com mais atrito para a família. | **Não recomendo** para dado financeiro real. |

Fontes (consultadas em 2026-12-23): [Cloudflare Zero Trust, plano grátis](https://costbench.com/software/business-vpn/cloudflare-zero-trust/free-plan/), [Tailscale, planos grátis](https://tailscale.com/kb/1154/free-plans), [guia de hospedagem grátis 2026](https://dev.to/abhijais1/free-nodejs-and-python-hosting-in-2026-what-each-free-tier-allows-5me), [Oracle Always Free](https://docs.oracle.com/iaas/Content/FreeTier/resourceref.htm). Os limites mudam: confira a página oficial no dia.

### 4.3 Pré-voo de segurança

Auditoria só de leitura do `security-auditor` (nada foi executado; o `.env.example` não foi lido por causa das permissões do projeto, então as variáveis vieram de `core/config.py` e dos docs). Veredito: **não expor ainda**. A base é boa para um projeto pessoal (seção D abaixo); o que falta é quase todo da operação e da borda. Fechados os bloqueantes, o caminho A ou o B serve para uso só da família; o C não serve para dado real. Os pontos que conferi no código estão marcados com (conferido); os demais são leitura do auditor.

#### Bloqueante (não expor sem isso)

| # | Item | O que existe e o que falta | Esforço |
| --- | --- | --- | --- |
| B1 | Modo de produção executável e documentado | Só há `pnpm start:all`, que roda `uvicorn --reload` e `next dev` (`scripts/dev.py:209`). `APP_ENV` assume `local` (`core/config.py:42`, conferido); em `local` o `/docs` fica ligado, a CSP aceita `unsafe-eval` e o cookie só ganha `Secure` se vier `X-Forwarded-Proto`. Falta o runbook do túnel: `APP_ENV=prod`, `next build` e `next start -H 127.0.0.1`, uvicorn sem `--reload`, tudo como serviço supervisionado. | M |
| B2 | Cloudflare Access sem hostname órfão | A API não valida o JWT do Access. Um hostname do túnel sem política, ou um Bypass largo no manifesto, deixa o app só com o login do próprio app. Política por e-mail com provedor de identidade com MFA; Bypass só em `/manifest.webmanifest`, `/icons/*` e `/apple-icon.png`. | P |
| B3 | Provar o IP real e os limites atrás do túnel | `client_ip` só confia no `CF-Connecting-IP` quando o par é loopback (`api/deps.py:109-130`, conferido). Validar com o túnel real que o Next repassa o cabeçalho e fixar `--no-proxy-headers` (ou `--forwarded-allow-ips`) no uvicorn. | P |
| B4 | Exportação LGPD pede a senha | `GET /account/export` (`api/routes/account.py:167`, conferido) devolve tudo, com as Finanças decifradas, só com o cookie; as demais rotas sensíveis da conta usam `password_check`. O threat model (linha 54) já diz "pedir a senha e limitar a frequência antes de expor pelo túnel". | P |
| B5 | 2FA ou passkey em todas as contas | É opcional por pessoa (ADR 0008). Ligar na conta de cada pessoa antes de convidar; impor por código é M. | P |
| B6 | Disco cifrado no computador do servidor | O threat model conta com "disco cifrado", e nada verifica isso. Banco, `.env` com as duas chaves e backups ficam no mesmo disco. Ligar o BitLocker (Windows Pro) e guardar a chave de recuperação fora do computador. | P |
| B7 | Backup com cópia fora da máquina, restauração testada | A cifra e a retenção 7/4/12 existem; a segunda cópia (`BACKUP_COPY_DIR`) é opcional e a tarefa agendada só roda com você logado e o Docker Desktop aberto. Antes de expor: ligar a cópia fora do computador, restaurar uma vez, guardar fora dele a chave privada do `age`, `APP_MASTER_KEY` e `APP_HASH_KEY`. | P |
| B8 | Portas só em loopback | Hoje está certo no código (compose, `next ... -H 127.0.0.1`, uvicorn padrão). O `Dockerfile` ouve em `0.0.0.0`: nunca rode `docker run -p 8000:8000`. Conferir que o Firewall do Windows não tem regra de entrada para 3000, 8000 e 5432. | P |

#### Recomendado

| # | Item | O que existe e o que falta | Esforço |
| --- | --- | --- | --- |
| R1 | O limitador de alterações ignora o IP do túnel | `api/main.py:157` usa `request.client.host`, não `client_ip` (conferido). Atrás do túnel todos dividem o mesmo balde (600 alterações e 30 importações por minuto), e o login passa por esse middleware: quem estourar o balde derruba todos com 429. O threat model (linha 44) diz o contrário. Corrigir o código e o texto. | P |
| R2 | Cookie com prefixo `__Host-` | Hoje é `carteira_session`, `HttpOnly`, `SameSite=Lax`, host-only; o prefixo exige `Secure` sempre, então só em produção. | P |
| R3 | Sessão mais curta e com inatividade | 30 dias fixos hoje; para uso exposto, 7 a 14 dias com renovação (junto com E4). | P |
| R4 | Teste que garante CSRF em toda rota que altera dados | A amostra do auditor encontrou tudo coberto, mas não há teste que percorra `app.routes`. | P |
| R5 | Papel do banco sem SUPERUSER | O compose usa o superusuário para a API. Separar o papel de migração do de execução (só DML). | M |
| R6 | Isolar a execução | A API roda no seu usuário do sistema; o leitor de PDF não é caixa de areia. Conteinerizar quebra a regra do IP (o par deixa de ser loopback), então pede uma lista de proxies confiáveis. | G |
| R7 | Compose e imagem mais firmes | `postgres:16-alpine` só por tag (o threat model fala em digest), sem `no-new-privileges`, `cap_drop`, limite de memória, `restart` na API nem `HEALTHCHECK`. | P |
| R8 | Rotina de atualização do servidor | O `apt-get upgrade` só roda no build e o Trivy só em PR; o Dependabot não cobre o compose. Rotina semanal: `git pull`, `uv sync --frozen`, `pip_audit_lock.py`, rebuild. | M |
| R9 | Supervisão e disponibilidade | Nada sobe API, web e `cloudflared` sozinhos, e o reinício do Windows Update derruba tudo. Serviços do Windows, ou um mini PC Linux com `systemd`. | M |
| R10 | Limite de requisições na borda da Cloudflare | Em `/api/auth/*` e `/api/auth/passkey/options` (já pendente no threat model). | P |
| R11 | Separar servidor e desenvolvimento | O mesmo computador roda o Claude Code com comandos auto-aprovados, o repositório e o `.env`. Ao menos usuário do sistema próprio e `.env` e backups fora do repositório; o ideal é máquina dedicada. | M |
| R12 | Lista de senhas vazadas | `core/security.py` tem 9 palavras; com 2FA obrigatório o risco cai. Adicionar uma lista offline (as 10 mil mais comuns). | P |
| R13 | Logs e alertas | Só vão para o `stderr`, sem arquivo nem rotação; falha de login fica só em memória e o IP não entra na auditoria. | M |
| R14 | Domínio só do app | `Sec-Fetch-Site` barra `cross-site`, mas um subdomínio irmão passa como `same-site`. Use um domínio ou subdomínio sem outros apps ao lado. | P |

**Desejável:** validar o JWT do Access na origem (defesa em profundidade, M); CSP sem `'unsafe-inline'` em scripts, com nonce ou hash (G, risco aceito no threat model); `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` e `upgrade-insecure-requests` (P); `/api/health` sem a versão para quem é externo (P); comando para trocar a `APP_HASH_KEY` (G; hoje só a chave mestra tem rotação); `APP_SESSION_SECRET` é exigida e não é usada (P, remover ou usar); rodar o ZAP manualmente contra o endereço real com o Access (M); monitor externo gratuito para `/api/health` e um script que recusa subir sem `APP_ENV=prod`, `WEBAUTHN_*` ou `BACKUP_*` (P).

**O que o auditor acha bom e deve ser preservado:** Argon2id com no máximo 4 hashes simultâneos, mensagem única e tempo constante no login, limite atômico por e-mail e IP, 2FA TOTP e passkeys, sessão com token de 256 bits e só o SHA-256 no banco; CSRF por cabeçalho próprio mais `Sec-Fetch-Site` e sem CORS; `Secure` forçado em staging e produção, com a configuração falhando ao subir se estiver insegura; cifra de campo AES-256-GCM com chave por pessoa; erro de validação sem devolver o valor digitado; `no-store` em toda resposta; redação de PII nos logs; backup cifrado com `age`, conferido em container sem rede e restaurado só em banco vazio; rotação da chave mestra em transação única; convite e redefinição só pelo administrador, com token no fragmento da URL e uso único; CI com gitleaks, Trivy, semgrep, pip-audit, ZAP semanal, ações fixadas por SHA, CODEOWNERS e ruleset na `main`; container da API sem root.

#### Comparação dos três caminhos para este tipo de dado (auditor)

- **A (Cloudflare):** os dados ficam no seu disco, mas o TLS termina na Cloudflare, que enxerga em claro a senha e o JSON financeiro. Um erro de política do Access (B2) deixa a app inteira pública.
- **B (Tailscale):** só os seus aparelhos veem o tráfego (WireGuard). Para passkey e PWA é preciso `tailscale serve` (HTTPS em `.ts.net`); com ele, deixe `TRUST_CLOUDFLARE_IP` **desligada**, porque o par é loopback e o cabeçalho passaria a ser forjável. Celular de familiar roubado e logado ainda abre a tela de login.
- **C (nuvem grátis):** o provedor vê o banco e a chave mestra fica no mesmo painel, então a cifra por campo protege pouco contra ele; a internet inteira bate no login; o comando `backup` usa `docker exec` no container local e não funciona com Postgres gerenciado; provável transferência internacional de dados (LGPD). Não usar com dado real.

#### O que nunca vai para o repositório público nem para nuvem de terceiros

- Segredos: `.env`, `APP_MASTER_KEY`, `APP_HASH_KEY`, `APP_SESSION_SECRET`, `POSTGRES_PASSWORD`, a chave privada do `age` e tokens do Pluggy, da Cloudflare e do Tailscale.
- Credenciais da borda: o JSON e o `cert.pem` do `cloudflared` (`~/.cloudflared/`; acrescentar `.cloudflared/` ao `.gitignore`) e o token do túnel.
- Dados: dump do banco, volume `pgdata`, pasta de backups, exportações LGPD, notas PDF, OFX, XLSX, CSV, prints, `data/` e `uploads/`.
- Backup `.dump.age` em repositório, release ou artefato do Actions: mesmo cifrado, cópia pública é eterna e permite ataque offline.
- Chave mestra no mesmo provedor do banco, ou `APP_MASTER_KEY` em segredos do GitHub: PR de fork não deve tocá-las.
- **Nunca ligar um runner self-hosted do GitHub no seu computador para este repositório público:** um PR de fork rodaria código arbitrário na máquina que guarda os dados.

**O threat model precisa de atualização** (fica para o PR que fechar os bloqueantes): corrigir a linha 44 (ou o código, R1); desfazer a duplicidade sobre `APP_ENV` nas linhas 118 a 121; registrar que o TLS termina na Cloudflare e acrescentar uma linha STRIDE para o túnel e o Access (hostname órfão, Bypass, JWT não validado), e outra para o Tailscale se for escolhido; mudar a linha 54 quando o B4 for feito; registrar o `APP_SESSION_SECRET` sem uso, a regra "servidor separado do desenvolvimento" (R11) e que conteinerizar quebra a regra do IP (R6); incluir esta auditoria no histórico de revisões.

### 4.4 Ordem sugerida

1. Código, em PRs pequenos: B4 (exportação pede a senha), R1 (limitador usa `client_ip`), B1 (runbook e script de produção), E1, E4, E5 e E6 (o E3 fica para o teste no celular).
2. Escolher A (ou B), com o `.env` de produção feito por você (`APP_ENV=prod`, chaves novas, nunca no repositório).
3. A: domínio na Cloudflare, túnel `cloudflared`, Access só com os e-mails da família e sem hostname órfão (B2), `TRUST_CLOUDFLARE_IP=true`, `WEBAUTHN_RP_ID` e `WEBAUTHN_ORIGINS` com o endereço. B: Tailscale no computador e nos celulares, `tailscale serve` para o HTTPS e `TRUST_CLOUDFLARE_IP` desligada.
4. Computador: BitLocker (B6), serviços que sobem sozinhos (R9) e Firewall sem portas de entrada (B8).
5. Backup cifrado com cópia fora do computador (`BACKUP_COPY_DIR`) e um teste de restauração antes de convidar (B7).
6. 2FA ou passkey na sua conta (B5), depois convidar uma pessoa de confiança, com a mensagem do convite pronta (E5).
7. Depois, notificações push (M6) e o PWA instalável.

## 5. Fora do escopo desta revisão

- O app não foi aberto no navegador nem os testes foram rodados pelos papéis; os achados de tela e de número vêm da leitura do código. O QA no navegador com a API de verdade depende do Docker.
- Os concorrentes são do conhecimento do consultor, sem comparação oficial de planos e preços.
- O custo do domínio e os limites de planos gratuitos mudam; a seção 4 vale para 2026-12-23.

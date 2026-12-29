# Revisão geral de 05/12/2026

Seis papéis revisaram a `main` (v1.34.0) por leitura de código: UX/UI, usuário final, dados (banco), métricas, testes e investimentos. "Conferido" = reaberto no código depois do relato. O que não repete: a [revisão de 04/12](2026-12-04-revisao-geral.md) e a [lista de ideias](2026-12-05-ideas-and-competitors.md).

Esforço: P (horas), M (um dia), G (vários dias). Situação: **corrigir** (em andamento nesta rodada), fila, **decisão** (precisa do dono).

## Alta gravidade

| #   | Achado                                                                                            | Quem          | Esforço | Conferido | Situação                                                                          |
| --- | ------------------------------------------------------------------------------------------------- | ------------- | ------- | --------- | --------------------------------------------------------------------------------- |
| 1   | Objetivo ou meta com prazo no mês atual aparece como "Prazo vencido" desde o dia 1                | UX, testes    | P       | sim       | corrigir                                                                          |
| 2   | Cache do CDI com buraco no meio não é completado: CDI sai baixo e o "% do CDI" inflado            | testes        | M       | sim       | corrigir                                                                          |
| 3   | `pnpm start:all` migra o banco real sem backup antes                                              | dados         | P       | sim       | corrigir                                                                          |
| 4   | Envio de aluguel com todos os arquivos recusados diz "Nada novo." e apaga a seleção e a senha     | UX            | P       | sim       | corrigir                                                                          |
| 5   | Cartão: fatura cobra compras anteriores ao saldo inicial, mas saldo e patrimônio as ignoram       | testes        | M       | sim       | feito (PR #154, 2026-12-06): toda compra do cartão conta no saldo e no patrimônio |
| 6   | "Patrimônio líquido" e histórico mensal usam bases diferentes (mercado, dólar, contas arquivadas) | métricas      | M       | sim       | corrigir o texto; ponte entre os dois na fila                                     |
| 7   | Concentração: o texto diz que renda fixa fica fora, mas o peso por classe a inclui                | investimentos | P/M     | sim       | corrigir o texto                                                                  |
| 8   | Telas de imposto não avisam que o aluguel está fora do relatório                                  | investimentos | P       | sim       | corrigir                                                                          |
| 9   | Conta ou investimento cadastrado depois parece crescimento no histórico                           | métricas      | M       | não       | feito (PR #161, 2026-12-06): a tela avisa que o salto vem do cadastro             |
| 10  | "Cadastro fechado" sem dizer o que fazer; não há convite                                          | usuário       | P/M     | não       | corrigir o texto; convite na fila                                                 |
| 11  | Quem só quer anotar gastos cai numa tela que só fala de B3                                        | usuário       | P       | não       | corrigir                                                                          |

## Média gravidade

| #   | Achado                                                                                                      | Quem                    | Esforço |
| --- | ----------------------------------------------------------------------------------------------------------- | ----------------------- | ------- |
| 12  | FGC: o emissor lido do nome pode ser o ano ou a taxa; apelidos do mesmo banco não se juntam                 | testes                  | M       |
| 13  | Fatura vencida há 2 meses ou mais some da Agenda                                                            | testes                  | M       |
| 14  | "Para terceiros (a receber)" conta como gasto nas médias e na poupança (feito: D1)                          | métricas                | M       |
| 15  | "Gasto médio" e cobertura da reserva têm bases diferentes entre telas (feito: D2, `realSpending`)           | métricas, investimentos | M       |
| 16  | "Com proventos" soma proventos de posições já zeradas sobre o custo atual                                   | métricas                | M       |
| 17  | Número mágico e média de proventos dividem por meses em que a pessoa não tinha o ativo                      | métricas                | M       |
| 18  | Mês sem importação aparece como "Entrou 0, Saiu 0"                                                          | métricas                | P       |
| 19  | Fechamento: imposto é sempre da carteira principal, sem rótulo                                              | UX                      | P       |
| 20  | Não há atalho para vencimentos na Visão geral; erro do DARF na Agenda fica sem "tentar de novo"             | UX                      | M       |
| 21  | Menus do computador e do celular divergem; "Metas", "Metas por ativo" e "Objetivos" confundem               | UX, usuário             | P       |
| 22  | Aluguel: termos sem explicação, vencidos assustam, difícil de achar a partir do "+" e da importação         | usuário, UX             | M       |
| 23  | Duas metas ligadas à mesma conta contam o saldo inteiro duas vezes                                          | usuário, UX             | P/M     |
| 24  | Compartilhamento: quem recebe não é avisado; "voltar" do celular fecha a visão; "Sair" parece sair da conta | usuário, UX             | M       |
| 25  | Aporte sugerido em Metas ignora preço teto e limite de concentração                                         | investimentos           | M       |
| 26  | Reserva soma o que só vence no futuro e não mostra a idade dos saldos                                       | investimentos           | M       |
| 27  | Não há visão de "quando o dinheiro volta" (vencimentos além de 60 dias)                                     | investimentos           | M       |
| 28  | Restauração do backup não roda em transação única; o runbook pede a chave depois da hora                    | dados                   | P       |
| 29  | Excluir carteira não cita notas, aluguel nem compartilhamentos                                              | dados                   | P       |
| 30  | Aluguel só se apaga contrato por contrato e não segue a troca de código                                     | dados                   | M       |

## Baixa gravidade

"Contratos liquidados" conta liquidações (métricas, P); nota de corretagem fica órfã ao desfazer a importação (dados, P); `backup-check` não conta todas as tabelas (dados, P); auditoria sem prazo de retenção (dados, P); validação relê todo o histórico a cada escrita (dados, M); alvos de toque pequenos em "Apagar" e "Editar" (UX, P); termos da Visão geral sem glossário (usuário, P); "Guardei mais" nos objetivos (usuário, P); FGC sem aviso de "perto do limite" (investimentos, P); "ainda cabem R$ X isentos" não diz até que data considera (investimentos, P); testes de virada de ano e de conta ligada apagada (testes, P).

## Segundo lote (usabilidade, feito)

Tela inicial vazia com três caminhos; aviso no cadastro; "Compras e vendas" com link na importação; aluguel no "+", na importação e no grupo Carteira do celular; "você emprestou / pegou emprestado" e o que fazer com prazo vencido; "Deixar de ver" na Família; "carteira principal" no imposto do fechamento; mês sem entrada nem saída tratado como sem movimento; o aviso de apagar carteira cita notas, aluguel e compartilhamento (itens 11, 18, 19, 29 e partes de 10, 21, 22 e 24).

## Terceiro lote (feito)

FGC lê o banco mesmo com ano ou taxa no fim do nome e junta os apelidos de Itaú e Caixa (12); a Agenda volta até achar uma fatura quitada e alcança o terceiro mês à frente (13); aviso de objetivos na mesma conta (23, parte); "Quando o dinheiro volta" na renda fixa (27); aviso de carteira recebida na Visão geral (24, parte).

O item 17 **não muda no número mágico**: a média do ano dividida pelo mês atual foi pedida pelo dono.

## Terceiro lote (robustez)

Cartão: toda compra importada conta no saldo e no patrimônio (item 5, decisão do dono); restauração do backup em transação única (item 28); desfazer a importação apaga a nota de corretagem que ficou sem nenhum negócio. Conferidos e sem mudança: item 16 (o total "com proventos" soma só posições abertas, cada uma com os próprios proventos) e a parte do item 25 sobre o preço teto (o ativo acima do teto já fica fora do plano; o limite de concentração só existe no navegador e fica na fila).

## Quarto lote (feito)

Convite de cadastro, reserva travada, aluguel por nota, `backup-check` completo, IP do Cloudflare, aviso do FGC, glossário, "Guardei mais", data dos isentos, aviso de fonte que entra depois no histórico (item 9, e a explicação do item 6), testes de virada de ano e de conta ligada apagada. Continuam fora: retenção da auditoria, "para terceiros" e o item 15 (decisões do dono), limite de concentração no servidor e a ponte numérica entre o patrimônio de hoje e o histórico.

## Ideias novas

| Ideia                                                                                 | Depende do dono?                      |
| ------------------------------------------------------------------------------------- | ------------------------------------- |
| "O que atualizar este mês": data do último dado de cada fonte, com botão de envio     | não                                   |
| Cascata "por que meu patrimônio mudou no mês" (sobra, valorização, proventos, câmbio) | não                                   |
| Escada de liquidez: quanto dá para usar hoje, em 30, 90 dias e depois                 | prazo de resgate de cada investimento |
| Exposição ao dólar e efeito de uma variação escolhida                                 | não                                   |
| Concentração por instituição somando contas e renda fixa                              | instituição de cada item              |
| Aluguel por ativo em 12 meses e vencimentos na Agenda                                 | não                                   |
| Buscar "ir para..." no topo e barra inferior configurável                             | não                                   |
| Convite de uso único para familiares                                                  | não                                   |
| Modo de exemplo com dados fictícios                                                   | não                                   |
| Folha imprimível para a família (onde está o quê, sem senhas)                         | não                                   |
| Resumo do mês em frases simples, calculado localmente                                 | não                                   |
| Tela "saúde dos dados" e segunda cópia do backup                                      | destino da cópia                      |

## Continua esperando o dono

IRPF do aluguel (texto oficial da regra de 2026), arquivo "Posição" da B3 anonimizado, CSV de corretora estrangeira, fonte fiscal dos recibos, casos de IR no exterior, domínio no Cloudflare, Pluggy, consentimento para IA.

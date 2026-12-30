# Planos de implementação

Planos gerados por `/new-feature` (`AAAA-MM-DD-<slug>.md`) e revisões por papéis (`/revisao-geral`). Situação conferida em 2026-12-07; o que depende do dono está em `2026-12-07-pendencias.md`.

O que falta, em ordem, está no [roadmap](../roadmap.md).

## Vivos

| Arquivo | Para que serve | Situação |
| --- | --- | --- |
| `2026-12-05-revisao-geral.md` | Revisão dos seis papéis: achados por gravidade, correções, decisões e ideias. | Correções nos PRs #150, #151 e #154; convite (#156), ponte do patrimônio (#163), achados 5 e 9 (#154 e #161); o que pede o dono foi para `2026-12-07-pendencias.md` |
| `2026-12-05-ideas-and-competitors.md` | O que apps parecidos oferecem, o que o projeto já cobre e as próximas ideias em ordem. | Lista viva; itens marcados como feitos ou em parte |
| `2026-12-07-revisao-projeto.md` | Revisão por papéis (investimentos, UX, dados, QA): o que foi feito e a fila priorizada. | Em andamento: fila aberta (memoização das leituras não feita, com o motivo) |
| `2026-12-07-pendencias.md` | Lista viva do que depende do dono (decisões, materiais e contas), com recomendação e status. | Viva: D1–D5 decididos; M1–M9 e as dúvidas fiscais abertas (conferida em 2026-12-18) |
| `2026-12-10-revisao-geral.md` | Revisão por papéis (investimentos, dados, UX, usuário final) do que falta para o app ficar completo: top 10, achados por área e ordem sugerida. | Em parte: top 10 itens 1, 2, 3, 4, 6 e 9 feitos (#220 a #246); o que falta está na seção 8 de `2026-12-11-padronizacao-e-historia.md` |
| `2026-12-11-padronizacao-e-historia.md` | Padronização visual (cartão, botões, números, estados), menu de 11 itens, uma história por tela, Visão geral só de investimentos e sugestões comparadas ao mercado. | Aberto: entregas 1 e 2 feitas (#249, #250); seção 8 é a lista única do que falta |
| `2026-12-23-revisao-geral.md` | Revisão por seis papéis (UX, dados, investimentos, usuário final, segurança): o que falta classificado (pedidos, essencial, números, telas, otimização, ideias), top 10, concorrentes e o plano para pôr o app na web sem custo, com o pré-voo de segurança. | Em parte (conferida em 2026-12-24): E1, E4a, E5 a E10, D1 a D4, D6, B4, R1, R4 e R12 feitos; o resto e o caminho de hospedagem seguem abertos |
| `2026-12-24-novas-ideias.md` | Prioridades atualizadas depois da revisão de 2026-12-23 e ideias novas de investimentos e imposto, controle financeiro, análise de dados e rotina, sem repetir as listas anteriores. | Lista viva; conferida no código em 2026-12-24: o que já existe, o que falta e a ordem estão em `2026-12-07-pendencias.md` |
| `2026-12-26-novas-ideias.md` | Ideias novas de FIIs, comparação com índices, gastos, relatórios e telas, com o que já está em andamento. |
| `2026-12-27-revisao-geral.md` | Revisão das 38 telas, o que foi corrigido (telas que pulavam, ajuda do Item ID) e as novas melhorias K1 a K12 e Q1 a Q4, com a ordem sugerida. |
| `2026-12-28-acerto-origem-caixinhas.md` | Acerto com a pessoa, de onde saiu o dinheiro e caixinhas do Nubank: o que o dono aprovou, em três entregas. |
| `2026-12-28-tabela-e-ligacoes.md` | Lançamentos em tabela e as 17 melhorias aprovadas pelo dono, em quatro entregas. | Em andamento: a primeira está feita |

## Encerrados

Ficam como registro do porquê; não precisa ler para trabalhar.

| Arquivo | Para que serve | Situação |
| --- | --- | --- |
| `2026-11-16-lgpd-account.md` | Exportar dados, apagar conta e sair dos outros dispositivos: objetivos, rotas, formato do export v1, tela "Conta e privacidade" e testes. | Concluído (PR #21, 2026-11-16) |
| `2026-11-16-investment-hub.md` | Central de investimentos (fase A): lançamentos manuais e extrato, classes com metas e plano de aporte, proventos (manual e Excel de Movimentação), evolução do valor aplicado e auditoria. | Concluído (PR #24, 2026-11-17) |
| `2026-11-18-holdings-reserve-movimentacao.md` | Renda fixa, Tesouro, fundos, cripto e saldo em conta pelo valor, reserva de emergência fora do patrimônio e carteira montada pelo extrato de Movimentação da B3. | Concluído (PR #26, 2026-11-19); custo de bonificação por fonte pública não feito |
| `2026-11-18-cdi-benchmark.md` | Rendimento da renda fixa e da reserva contra o CDI nos mesmos dias (Modified Dietz, CDI do Banco Central com cache) e aviso de saldo desatualizado. | Concluído (PR #27, 2026-11-19) |
| `2026-11-19-position-metrics-rebalance.md` | Preço teto (com sugestão Bazin), resultado com proventos, metas por ativo e plano de aporte em dois níveis. | Concluído (PR #29, 2026-11-19) |
| `2026-11-19-portfolio-analysis.md` | Tela de análise: histórico do valor com fechamentos públicos, rankings, cotação × preço médio × preço teto e recomendação de compra. | Concluído (PR #33, 2026-11-19) |
| `2026-11-19-ui-redesign.md` | Redesenho: layout mais largo, visão geral em painel com a faixa do mercado, Posições numa tabela só e o agente assessor local. | Concluído (PR #35, 2026-11-20) |
| `2026-11-20-income-tax.md` | IR mensal (termômetro dos R$ 20 mil, prejuízo por grupo, IRRF, DARF) e declaração anual (Bens e Direitos, rendimentos, renda variável). | Concluído (PR #37, 2026-11-21); day trade e exterior pendentes (M5) |
| `2026-11-22-multiple-portfolios.md` | Várias carteiras por pessoa, uma principal (a do imposto e da reserva), FK composta e header `X-Carteira-Portfolio` (ADR 0009). | Concluído (PR #41, 2026-11-22) |
| `2026-11-22-darf-payments.md` | DARF pago e avisos: situação de cada mês, selo no menu e cartão na Visão geral. | Concluído (PR #45, 2026-11-23) |
| `2026-11-23-password-change-reset.md` | Troca de senha logado e redefinição por link de uso único gerado pelo administrador (ADR 0010). | Concluído (PR #47, 2026-11-23) |
| `2026-11-23-encrypted-backup.md` | Backup cifrado com age, retenção 7/4/12, conferência por restauração e agendamento no Windows. | Concluído (PR #49, 2026-11-23); segunda cópia depende de D4 |
| `2026-11-23-finance-hub.md` | Finanças: contas, cartões, OFX e planilhas, categorias com regras, transferências, parcelas, orçamento e previsão; fases F1–F3 (ADR 0014). | Concluído: F1 (PR #60, 2026-11-29), F2 (PR #61, 2026-11-30), F3 (PRs #70 a #83, 2026-12-01 e 2026-12-02); Pluggy depende de M7 |
| `2026-11-24-automatic-income.md` | Proventos automáticos dos anúncios públicos da B3, JCP versionado, origem `auto` e substituição pelo real (ADR 0011). | Concluído (PR #54, 2026-11-28) |
| `2026-11-28-asset-distribution.md` | Distribuição da carteira em rosca e cadastro editável dos ativos, com setor e segmento sugeridos pela B3 (ADR 0012). | Concluído (PRs #56 e #57, 2026-11-28) |
| `2026-11-28-appearance-and-round.md` | Rodada de 28/11 (concorrentes e ordem das entregas) e os temas Mata claro e escuro, Branco e Preto. | Concluído: temas (PR #55); a ordem da rodada foi toda entregue |
| `2026-11-29-edit-imported.md` | Editar e excluir negociações e proventos vindos de arquivo sem que reimportar desfaça a correção. | Concluído (PR #59, 2026-11-29) |
| `2026-11-30-insights-and-charts.md` | Fases depois da rodada de usabilidade: visão consolidada, rentabilidade, Finanças F3, proventos e metas, gráficos, fechamento do mês, avisos, notas e família. | Fases 1 a 6 e 8 concluídas; 7 (avisos) em parte, push depende de M6; 9 (família) em parte |
| `2026-12-04-revisao-geral.md` | Achados da revisão de UX e de dados, priorizados, com o que já foi feito. | Concluída (um item parcial: coluna fixa no calendário; um aceito) |
| `2026-12-04-brokerage-notes.md` | Notas de corretagem (leitor, importação na tela) e de empréstimo (aluguel, IRPF). | Entregas 1 a 3 concluídas (2026-12-04 a 2026-12-06); IRPF do aluguel depende de M1 |
| `2026-12-05-magic-number-asset-goals.md` | Número mágico por ativo e metas por quantidade ou valor, em etapas. | Concluído (PRs #138 e #141, 2026-12-05) |
| `2026-12-14-revisao-geral.md` | Revisão por seis papéis depois dos PRs #290 a #298: o que o #302 já corrigiu, top 10, achados por área (incluindo dados e desempenho) e ordem sugerida. | Quase toda feita: top 10 pronto; a situação de cada item está na seção 6 |
| `2026-12-18-ficha-irpf-por-ativo.md` | Ficha do IRPF por ativo: tabela comparativa, campos na ordem do programa, CNPJ e razão social no cadastro (lista fixa, CVM, B3) e histórico por ano. | Implementado neste PR |
| `2026-12-14-provento-por-cota.md` | Provento lançado à mão por cota e data com, refeito quando o passado do ledger muda; avisos na central de inconsistências (ADR 0023). | Implementado neste PR |
| `2026-12-23-faixa-de-preco.md` | Faixa de preço na tela Oportunidades: média, mínima e máxima dos últimos 30, 60, 90 e 120 dias ao lado do PM e do teto; regras da janela e limites. | Implementado neste PR |
| `2026-12-26-financas-num-lugar-so.md` | Reforma de Finanças em seis etapas: saldo e fechamento, cobranças, tela completa de lançamento, lista única, regras que aprendem e gráficos. |
| `2026-12-27-automatizar-o-fluxo.md` | O que mais dá para automatizar no fluxo do dono (L1 a L6): backup, proventos, pendências num lugar só, lembrete e pasta de arquivos. | Implementado |
| `2026-12-27-telas-e-fluxos.md` | Revisão das telas (quebras de linha, colunas vazias), automações M1 a M4 e ideias N1 a N6. | M1 a M4 e N1 a N6 implementadas |
| `2026-12-29-aperto-dividas-e-diario.md` | O modelo de planejador completo comparado com o app, e o que entrou: dinheiro por prazo, teste de aperto, ordem das dívidas, quedas dia a dia e diário de decisões. Regras, rotina e pontos cegos. | Implementado |
| `2026-12-29-triagem-de-ideias.md` | Lista de ideias de fora comparada com o app: o que entrou, o que já existia e o que ficou de fora, com o motivo. | Implementado |
| `2026-12-29-lancamento-que-falta.md` | Criar a compra devolvida na tela do lançamento, separá-la da fatura sem contar duas vezes, data de referência e tabela com títulos fixos. | Implementado |
| `2026-12-30-investimentos-mais-claros.md` | Menu, Visão geral, Posições, Proventos, Análise, Oportunidades, imposto e metas: o que foi achado no código e seis entregas. | Em andamento: as duas primeiras estão feitas |

# Roadmap

## Fase 0: Fundação ✅
Estrutura, qualidade, segurança de pipeline, configuração do Claude Code (ADR 0001).

## Fase 1: MVP de investimentos + finanças básicas
- ✅ Núcleo do domínio: `Money`, lançamentos (`Trade`, `Split`), posição e preço médio com resultado realizado (puro, sem persistência).
- ✅ Auth (Argon2id + TOTP), usuários isolados, criptografia de PII: verificação em duas etapas, chave de dados por pessoa, limite de alterações e `statement_timeout` (ADR 0008). Troca de senha e redefinição por link do administrador, sem e-mail (2026-11-23, ADR 0010). Pendente: passkeys com o túnel, rotação da chave mestra.
- ✅ Classe de ativo (sugerida pelo código, editável) e persistência do ledger (PostgreSQL + Alembic).
- ✅ Lançamentos manuais (criar, editar, excluir) com extrato e aportes por mês; evolução do valor aplicado.
- ✅ Prévia da carteira sem login e sem banco: upload do modelo CSV ou do Excel de Negociação da B3 → tela `/carteira` com posições, preço médio, vendas e resumo por moeda (só no ambiente local).
- ✅ Cotação atual (Yahoo Finance, opt-in): valor de mercado, resultado não realizado (R$ e %) e variação do dia por ativo e por moeda.
- ✅ Interface do app: menu lateral/barra inferior, Visão geral (patrimônio, alocação, variações), Posições, Importar e páginas "em breve" de Proventos, IR e Finanças.
- ✅ Carteira salva (API): PostgreSQL + Alembic, login com Argon2id e sessão por cookie, importação idempotente com desfazer, isolamento entre usuários. Web com tela de entrar/criar conta, carteira lida do banco e histórico de importações com desfazer.
- Importação persistida e idempotente: Excel B3, template próprio (BR/exterior), OFX.
- ✅ Posições por classe com metas e plano de aporte (rebalancear só comprando).
- Cotações (brapi, Tesouro), PTAX, CDI/IPCA.
- ✅ Proventos recebidos: manual e Excel de Movimentação da B3, com indicadores, meses, ranking e yield on cost. Proventos automáticos estimados dos anúncios públicos da B3 (2026-11-24, ADR 0011). Pendente: conferência pelo Yahoo e agenda de proventos a receber.
- ✅ Auditoria de mudanças (`audit_events`) visível em Conta.
- Patrimônio e rentabilidade vs CDI/IBOV.
- ✅ Central financeira F1 (2026-11-30, PR #60, ADR 0014): contas por pessoa, extrato OFX, categorias com regras, transferências e resumo do mês. Patrimônio líquido consolidado (investimentos da carteira principal + reserva + contas − faturas), taxa de poupança, reserva em meses de gasto e proventos × gastos: fase 1 do plano `2026-11-30-insights-and-charts.md`.
- ✅ Edição dos lançamentos importados (2026-11-30, PR #59) e troca de código de-para (2026-11-30, PR #58, ADR 0013).

## Fase 2: Fiscal + finanças avançadas
- ✅ Apuração mensal de IR por categoria, prejuízo a compensar, DARF (2026-11-20). Registro de DARF pago, com a situação de cada mês e avisos no menu e na Visão geral (2026-11-22). Pendente: day trade e exterior (PTAX).
- ✅ IRPF anual: Bens e Direitos e rendimentos, com "copiar descrição" (2026-11-20). Pendente: exterior e valor de renda fixa (dúvidas 10 e 11).
- ✅ Notas de corretagem SINACOR em PDF (2026-12-04, ADR 0017): taxas exatas nos lançamentos, com prévia e "Desfazer". Pendente: notas de empréstimo (aluguel) e o imposto delas (plano `2026-12-04-brokerage-notes.md`).
- ✅ Cartão (F2, 2026-11-30, PR #61): faturas pelo fechamento, pagamento como transferência, parcelas previstas e importação de planilha CSV/XLSX.
- Finanças F3 (próxima): orçamento × gasto com alertas, recorrências "a cada N meses", fluxo de caixa projetado de 12 meses e tela completa de regras. Depois: tags e conciliação.
- Categorização com LLM opt-in.

## Fase 3: Família e planejamento
- Grupo familiar (visão consolidada, só leitura). ✅ Primeira parte (2026-12-05, ADR 0018): compartilhar uma carteira, só para ver, com outra conta.
- Pluggy/Open Finance (opt-in).
- Metas (reserva, objetivos). ✅ Rebalanceamento por classe (% ideal e plano de aporte).
- Despesas dedutíveis no IRPF; anexos de comprovantes; simulador de independência financeira.
- LGPD: exportar/apagar dados. Acesso remoto via Cloudflare Tunnel + Access.
- ✅ Backup diário cifrado (age, chave pública), retenção 7/4/12 e teste de restauração (2026-11-23, runbook `backup-restore.md`).

## Fase 4: Inteligência
- Insights (variação de gastos, assinaturas esquecidas, concentração da carteira).
- ✅ Agenda de vencimentos e proventos com arquivo de calendário (2026-12-05).
- Notificações push no PWA (data-com, pagamento, DARF, vencimentos).


## Fase B (2026-11-18): renda fixa e outros, reserva e extrato completo

- Feito: investimentos acompanhados pelo valor (renda fixa, Tesouro, fundos, cripto, saldo em conta), reserva de emergência fora do patrimônio com meta e rendimento, eventos corporativos com custo a informar e o extrato de Movimentação da B3 montando a carteira inteira (ADR 0004, plano `docs/plans/2026-11-18-holdings-reserve-movimentacao.md`).
- Itens 1 e 5 da tabela abaixo: o 1 está feito; o 5 está feito pelo valor (saldo informado), e falta o indexador com marcação na curva.
- Feito depois (2026-11-19): rendimento da reserva e da renda fixa comparado ao CDI dos mesmos dias (ADR 0005) e aviso de saldo desatualizado.
- Novos próximos passos:
  - aluguel de ações e reembolsos do extrato como proventos;
  - custo de bonificação e subscrição sugerido por fonte pública (opt-in).

## Plano de 2026-11-30

As próximas entregas seguem as fases de `docs/plans/2026-11-30-insights-and-charts.md`: visão consolidada, rentabilidade contra índices, Finanças F3, proventos e metas, gráficos da carteira, fechamento do mês, avisos, notas de corretagem e família.

## Próximos passos priorizados (depois da fase A)

Ordem sugerida pelo valor para centralizar tudo e pelo que já existe no modelo de dados.

| #  | Ideia                                                                                                       | Por quê                                                                                                         | Depende de                                                         |
|----|-------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| 1  | **Eventos corporativos do Excel de Movimentação** (desdobramento, grupamento, bonificação)                  | O extrato da B3 já traz essas linhas; hoje elas são ignoradas e o preço médio fica errado depois de um desdobro | `Split` já existe no domínio; falta persistir e ler do extrato     |
| 2  | ✅ **IR mensal: termômetro dos R$ 20 mil e DARF** (2026-11-20, ADR 0007)                                                              | Vendas por mês e categoria, isenção, prejuízo a compensar, código e vencimento do DARF                          | Skill `tax-rules`, `tax-validator` e casos em `docs/fiscal/casos/` |
| 3  | ✅ **IRPF: Bens e Direitos prontos para copiar** (2026-11-20; exterior e renda fixa ficam para conferir)                                                               | Posição em 31/12 a custo por grupo e código da Receita, rendimentos isentos e JCP                               | Item 2 e documentação fiscal                                       |
| 4  | ✅ **Rentabilidade real** (2026-12-01, ADR 0015: ponderada no tempo contra CDI, IPCA e Ibovespa, mês a mês e maior queda; falta o dólar pela PTAX) (patrimônio a mercado mês a mês, contra CDI e IBOV)                                  | O gráfico mais pedido nos apps de referência; tabela ano × mês                                                  | Cotações históricas (opt-in) e série do CDI (BCB SGS), em ADR nova |
| 5  | **Renda fixa e Tesouro** (CDB, LCI/LCA, Tesouro com indexador e vencimento)                                 | Hoje só entram ativos negociados por quantidade                                                                 | Modelo novo: aplicação, indexador, marcação na curva               |
| 6  | ✅ **Patrimônio total em reais** (2026-12-04, ADR 0016: dólar pela PTAX de venda)                            | Uma visão única com o exterior junto                                                                            | Série PTAX datada (BCB)                                            |
| 7  | **Metas de patrimônio e renda passiva**                                                                     | "Quando chego a R$ X" e "quanto falta para R$ Y por mês de proventos"                                           | Histórico (fase A) e proventos (fase A)                            |
| 8  | **Agenda de proventos a receber**                                                                           | Data com e pagamento futuros; projeção dos próximos 12 meses                                                    | Fonte pública de eventos, opt-in                                   |
| 9  | ✅ **Notas de corretagem (PDF SINACOR)** (2026-12-04, ADR 0017)                                                                       | Custos exatos por operação e IRRF                                                                               | Conector novo                                                      |
| 10 | ✅ **Central financeira (Mobills)**: OFX, categorias com regras, cartões (F1 e F2; orçamento na F3)                            | Gastos e investimentos no mesmo lugar; patrimônio líquido completo                                              | Modelo de contas e lançamentos financeiros                         |
| 11 | **Análise da carteira**: concentração, setores, melhores e piores do período, alertas de desequilíbrio      | Insights que hoje exigem planilha                                                                               | Classes (fase A) e cotações                                        |
| 12 | **Família e celular**: convite com visão consolidada só leitura; PWA instalável com avisos (data com, DARF) | Pedido original do projeto                                                                                      | Auditoria (fase A) e Cloudflare Tunnel                             |

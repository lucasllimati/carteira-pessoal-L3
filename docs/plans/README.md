# Planos de implementação

Planos gerados por `/new-feature` (`AAAA-MM-DD-<slug>.md`).

| Arquivo | Para que serve |
|---|---|
| `2026-11-16-lgpd-account.md` | Exportar dados, apagar conta e sair dos outros dispositivos: por quê, objetivos e antiobjetivos, abordagens, rotas, formato do export v1, tela "Conta e privacidade" e testes. |
| `2026-11-16-investment-hub.md` | Central de investimentos (fase A): lançamentos manuais e extrato, classes de ativo com metas e plano de aporte, proventos (manual e Excel de Movimentação da B3), evolução do valor aplicado e auditoria; decisões, escopo e ordem. |
| `2026-11-18-holdings-reserve-movimentacao.md` | Renda fixa, Tesouro, fundos, cripto e saldo em conta (investimentos pelo valor), reserva de emergência fora do patrimônio com rendimento, e carteira montada pelo extrato de Movimentação da B3 (regras de cada linha, eventos com custo pendente, importação tolerante e casamento entre fontes). |
| `2026-11-18-cdi-benchmark.md` | Rendimento da renda fixa e da reserva comparado ao CDI nos mesmos dias (períodos entre saldos, Modified Dietz, CDI diário do Banco Central com cache) e aviso de saldo desatualizado. |
| `2026-11-19-position-metrics-rebalance.md` | Preço teto por ativo (com sugestão Bazin), resultado com proventos por posição e na visão geral, metas por ativo dentro da classe e plano de aporte em dois níveis (classe e ativo, sem os acima do teto); decisões e tarefas. |
| `2026-11-19-portfolio-analysis.md` | Tela de análise para decidir o próximo aporte: histórico do valor de mercado recalculado com fechamentos públicos (sem guardar valores da pessoa), rankings, cotação × preço médio × preço teto e recomendação de compra; abordagens, decisões e tarefas. |
| `2026-11-20-income-tax.md` | IR mensal (termômetro dos R$ 20 mil, prejuízo por grupo, IRRF, DARF com vencimento) e declaração anual (Bens e Direitos pelo custo, rendimentos por código, renda variável): fontes validadas, decisões conservadoras, estimativa pela data de liquidação e tarefas. |
| `2026-11-19-ui-redesign.md` | Redesenho pedido com prints: layout encostado na barra lateral e mais largo, visão geral em painel com a faixa do mercado (indicadores do dia), Posições numa tabela só com filtros, correção do rendimento da renda fixa e o agente assessor local. |
| `2026-11-22-multiple-portfolios.md` | Várias carteiras por pessoa (como no Investidor10): uma principal (a do imposto e da reserva) e outras de acompanhamento; repositórios amarrados à carteira, FK composta, header `X-Carteira-Portfolio`, rotas `/portfolios`, seletor na web e exportação v8; decisões e tarefas (ADR 0009). |
| `2026-11-22-darf-payments.md` | DARF pago e avisos: pagamento informado pela pessoa (data, principal, multa e juros da guia; sem calcular atraso), situação de cada mês (a pagar, vencido, pago, pago a menor), selo no menu e cartão na Visão geral; decisões e tarefas. |
| `2026-11-23-password-change-reset.md` | Troca de senha logado (senha atual, 2FA, encerra os outros aparelhos e troca o cookie) e redefinição sem e-mail por link de uso único gerado pelo administrador (`carteira.admin reset-link`), com decisões e tarefas (ADR 0010). |
| `2026-11-23-encrypted-backup.md` | Backup cifrado com age para chave pública (privada fora da máquina), dump dentro do container, retenção 7/4/12, conferência por restauração num banco temporário e agendamento no Windows; decisões e tarefas. |

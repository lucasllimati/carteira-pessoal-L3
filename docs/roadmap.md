# Roadmap

## Fase 0: Fundação ✅
Estrutura, qualidade, segurança de pipeline, configuração do Claude Code (ADR 0001).

## Fase 1: MVP de investimentos + finanças básicas
- ✅ Núcleo do domínio: `Money`, lançamentos (`Trade`, `Split`), posição e preço médio com resultado realizado (puro, sem persistência).
- Auth (Argon2id + TOTP), usuários isolados, criptografia de PII.
- ✅ Classe de ativo (sugerida pelo código, editável) e persistência do ledger (PostgreSQL + Alembic).
- ✅ Lançamentos manuais (criar, editar, excluir) com extrato e aportes por mês; evolução do valor aplicado.
- ✅ Prévia da carteira sem login e sem banco: upload do modelo CSV ou do Excel de Negociação da B3 → tela `/carteira` com posições, preço médio, vendas e resumo por moeda (só no ambiente local).
- ✅ Cotação atual (Yahoo Finance, opt-in): valor de mercado, resultado não realizado (R$ e %) e variação do dia por ativo e por moeda.
- ✅ Interface do app: menu lateral/barra inferior, Visão geral (patrimônio, alocação, variações), Posições, Importar e páginas "em breve" de Proventos, IR e Finanças.
- ✅ Carteira salva (API): PostgreSQL + Alembic, login com Argon2id e sessão por cookie, importação idempotente com desfazer, isolamento entre usuários. Web com tela de entrar/criar conta, carteira lida do banco e histórico de importações com desfazer.
- Importação persistida e idempotente: Excel B3, template próprio (BR/exterior), OFX.
- ✅ Posições por classe com metas e plano de aporte (rebalancear só comprando).
- Cotações (brapi, Tesouro), PTAX, CDI/IPCA.
- ✅ Proventos recebidos: manual e Excel de Movimentação da B3, com indicadores, meses, ranking e yield on cost. Pendente: proventos a receber (agenda) e importação automática.
- ✅ Auditoria de mudanças (`audit_events`) visível em Conta.
- Patrimônio e rentabilidade vs CDI/IBOV.
- Central financeira: contas, categorias, categorização por regras, transferências, patrimônio líquido consolidado.

## Fase 2: Fiscal + finanças avançadas
- Apuração mensal de IR por categoria, prejuízo a compensar, DARF.
- IRPF anual: Bens e Direitos e rendimentos, com "copiar descrição".
- Notas de corretagem SINACOR (taxas exatas).
- Cartão: faturas e parcelamentos; recorrências; orçamento com alertas; fluxo de caixa projetado; tags; conciliação.
- Categorização com LLM opt-in.

## Fase 3: Família e planejamento
- Grupo familiar (visão consolidada, só leitura).
- Pluggy/Open Finance (opt-in).
- Metas (reserva, objetivos). ✅ Rebalanceamento por classe (% ideal e plano de aporte).
- Despesas dedutíveis no IRPF; anexos de comprovantes; simulador de independência financeira.
- LGPD: exportar/apagar dados. Acesso remoto via Cloudflare Tunnel + Access.

## Fase 4: Inteligência
- Insights (variação de gastos, assinaturas esquecidas, concentração da carteira).
- Notificações push no PWA (data-com, pagamento, DARF, vencimentos).

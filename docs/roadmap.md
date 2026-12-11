# Roadmap

Situação conferida em 2026-12-07 (main até o PR #191). ✅ = entregue, com a data do merge. O que depende de decisão, material ou conta do dono está em [plans/2026-12-07-pendencias.md](plans/2026-12-07-pendencias.md) (itens D1–D5 e M1–M9).

## Fase 0: Fundação ✅

Estrutura, qualidade, segurança de pipeline, configuração do Claude Code (ADR 0001).

## Fase 1: MVP de investimentos + finanças básicas ✅

- ✅ Núcleo do domínio: `Money`, lançamentos (`Trade`, `Split`, `CorporateEvent`), posição e preço médio com resultado realizado.
- ✅ Auth (Argon2id + TOTP), usuários isolados, criptografia de PII: verificação em duas etapas, chave de dados por pessoa, limite de alterações e `statement_timeout` (2026-11-22, ADR 0008). Troca de senha e redefinição por link do administrador, sem e-mail (2026-11-23, ADR 0010). Limpeza periódica de sessões, desafios, links e convites vencidos (2026-12-07, #188).
- ✅ Classe de ativo (sugerida pelo código, editável) e persistência do ledger (PostgreSQL + Alembic).
- ✅ Lançamentos manuais (criar, editar, excluir) com extrato e aportes por mês; evolução do valor aplicado.
- ✅ Prévia da carteira sem login e sem banco (só no ambiente local).
- ✅ Cotação atual (Yahoo Finance, opt-in): valor de mercado, resultado não realizado e variação do dia; aviso de cotação desatualizada na Visão geral (2026-12-07, #183).
- ✅ Interface do app: menu lateral e barra inferior, Visão geral, Posições, Importar, busca "Ir para…" com Ctrl/Cmd+K (2026-12-06, #173) e temas (2026-11-28).
- ✅ Carteira salva (API): login, importação idempotente com desfazer, isolamento entre usuários. Várias carteiras por pessoa (2026-11-22, ADR 0009).
- ✅ Importação persistida e idempotente: Excel de Negociação e de Movimentação da B3, modelo CSV próprio (BR e exterior) e OFX (Finanças, 2026-11-29).
- ✅ Posições por classe com metas e plano de aporte (rebalancear só comprando), com metas e preço teto por ativo (2026-11-19).
- Cotações e índices: ✅ CDI (2026-11-19, ADR 0005), IPCA (2026-12-01, ADR 0015) e PTAX (2026-12-04, ADR 0016) do Banco Central. Falta: brapi e Tesouro Transparente.
- ✅ Proventos recebidos (manual e Excel de Movimentação), com indicadores, ranking e yield on cost. Proventos automáticos estimados dos anúncios da B3 (2026-11-24, ADR 0011). Falta: conferência pelo Yahoo.
- ✅ Auditoria de mudanças (`audit_events`) visível em Conta.
- ✅ Patrimônio e rentabilidade: rentabilidade ponderada no tempo contra CDI, IPCA e Ibovespa (2026-12-01, ADR 0015), dólar e S&P 500 (2026-12-05); carteira inteira em reais, com o dólar pela PTAX de cada dia (2026-12-08, ADR 0019); patrimônio total em reais pela PTAX (2026-12-04); patrimônio mês a mês (2026-12-05).
- ✅ Central financeira F1 (2026-11-29, ADR 0014): contas, extrato OFX, categorias com regras, transferências e resumo do mês. Visão consolidada: patrimônio líquido, taxa de poupança, reserva em meses e proventos × gastos (2026-11-30).
- ✅ Edição dos lançamentos importados e troca de código de-para (2026-11-29, ADR 0013).

## Fase 2: Fiscal + finanças avançadas

- ✅ Apuração mensal de IR por categoria, prejuízo a compensar e DARF (2026-11-21, ADR 0007). DARF pago, situação de cada mês e avisos (2026-11-23). Falta: day trade e exterior (depende de M5).
- ✅ IRPF anual: Bens e Direitos e rendimentos com "copiar descrição" (2026-11-21). Pacote para o contador em HTML (2026-12-05). Falta: exterior e valor de renda fixa (dúvidas 10 e 11 em `docs/fiscal/duvidas.md`).
- ✅ Notas de corretagem SINACOR em PDF: taxas exatas, várias de uma vez e o IRRF da nota na apuração (2026-12-04 e 2026-12-05, ADR 0017).
- ✅ Notas de empréstimo (aluguel de ações): contratos, rendimento por ano e por ativo em 12 meses, prazos na Agenda (2026-12-05 a 2026-12-06). Falta: imposto e IRPF do aluguel (depende de M1; conferência do resumo, M9).
- ✅ Cartão (F2, 2026-11-30): faturas pelo fechamento, pagamento como transferência, parcelas previstas e planilha CSV/XLSX.
- ✅ Finanças F3: orçamento × gasto com aviso (2026-12-01), previsões "a cada N meses" e saldo projetado de 12 meses (2026-12-02), tela completa de regras e sugestões pelo histórico (2026-12-02), calendário de gastos e limite do cartão (2026-12-02), importação de vários extratos (2026-12-04), etiquetas e marca "conferido" (2026-12-05), lista de lançamentos sempre de um mês (2026-12-07).
- Categorização com LLM opt-in (depende de M7).

## Fase 3: Família e planejamento

- ✅ Família (2026-12-05, ADR 0018): compartilhar uma carteira, só para ver, com outra conta; convite de cadastro de uso único gerado pelo administrador, com lista e revogação (2026-12-06). Falta: visão consolidada da família inteira.
- Pluggy/Open Finance, opt-in (depende de M7).
- ✅ Metas: reserva de emergência (2026-11-19), rebalanceamento por classe e por ativo (2026-11-19), metas de patrimônio e renda passiva (2026-12-04), número mágico e metas por ativo em etapas (2026-12-05), objetivos com nome e prazo (2026-12-05) e simulador de meta e de "viver de renda" (2026-12-01 e 2026-12-05). Revisão anual das premissas (2026-12-07).
- Despesas dedutíveis no IRPF: as etiquetas juntam o que a pessoa marcou, sem classificar (recibos dependem de M4); anexos de comprovantes ainda não.
- ✅ LGPD: exportar e apagar os dados (2026-11-16). Acesso remoto via Cloudflare Tunnel + Access: falta (depende de M6; `TRUST_CLOUDFLARE_IP` já existe, desligado).
- ✅ Backup diário cifrado (age), retenção 7/4/12 e teste de restauração (2026-11-23); aviso de backup atrasado (2026-12-05). Falta: segunda cópia (depende de D4).
- Pendente de segurança: passkeys (com o túnel) e rotação da chave mestra.

## Fase 4: Inteligência

- ✅ Análise da carteira (2026-11-19): evolução do valor, rankings, cotação × preço médio × preço teto e lista de acompanhamento; distribuição por setor, segmento e gestora (2026-11-28); composição e cascata do ganho (2026-12-01); concentração com limites por ativo e classe (2026-12-05, no servidor em 2026-12-06), exposição ao dólar (2026-12-06), FGC por banco emissor (2026-12-05) e onde está o dinheiro por instituição (2026-12-06).
- ✅ Insights de gastos: "Gastos que voltam" e "Textos que se repetem" (2026-12-02), o que mudou por categoria e o mês em poucas palavras no Fechamento do mês (2026-12-01, 2026-12-04 e 2026-12-06).
- ✅ Agenda de proventos: anunciados e projeção de 12 meses (2026-12-04), com os anunciados separados do lançado e do estimado na projeção (2026-12-08, ADR 0011); Agenda de vencimentos (DARF, faturas, proventos, renda fixa, aluguel) com arquivo de calendário (2026-12-05).
- Notificações push no PWA (depende de M6: o PWA exige HTTPS). O app ainda não é instalável (sem manifesto).

## Próximos passos priorizados

| #   | Ideia                                                                                           | Situação                                                                                                                   |
| --- | ----------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| 1   | Eventos corporativos do extrato de Movimentação (desdobro, grupamento, bonificação, subscrição) | ✅ 2026-11-19 (ADR 0004); custo de bonificação e subscrição informado à mão                                                |
| 2   | IR mensal: termômetro dos R$ 20 mil e DARF                                                      | ✅ 2026-11-21 (ADR 0007)                                                                                                   |
| 3   | IRPF: Bens e Direitos prontos para copiar                                                       | ✅ 2026-11-21; exterior e renda fixa a conferir                                                                            |
| 4   | Rentabilidade real contra CDI, IPCA, Ibovespa, dólar e S&P 500                                  | ✅ 2026-12-01, 2026-12-05 (ADR 0015) e carteira inteira em reais em 2026-12-08 (ADR 0019)                                  |
| 5   | Renda fixa e Tesouro com indexador e vencimento                                                 | Parcial: pelo valor informado (2026-11-19), com vencimento e taxa combinada em texto (2026-12-05); falta marcação na curva |
| 6   | Patrimônio total em reais                                                                       | ✅ 2026-12-04 (ADR 0016)                                                                                                   |
| 7   | Metas de patrimônio e renda passiva                                                             | ✅ 2026-12-04                                                                                                              |
| 8   | Agenda de proventos a receber                                                                   | ✅ 2026-12-04; anunciados na projeção em 2026-12-08                                                                        |
| 9   | Notas de corretagem (PDF SINACOR)                                                               | ✅ 2026-12-04 (ADR 0017)                                                                                                   |
| 10  | Central financeira: OFX, categorias, cartões, orçamento                                         | ✅ F1 2026-11-29, F2 2026-11-30, F3 2026-12-01 a 2026-12-07                                                                |
| 11  | Análise da carteira: concentração, setores, alertas                                             | ✅ 2026-11-19 a 2026-12-06                                                                                                 |
| 12  | Família e celular                                                                               | Família ✅ 2026-12-05; PWA instalável e avisos dependem de M6                                                              |
| 13  | Número mágico em níveis, como XP (pedido em 2026-12-11)                                         | A fazer: ver abaixo                                                                                                        |

### 13. Número mágico em níveis (XP)

Pedido do dono em 2026-12-11, para refinar o número mágico e as metas por ativo (`/metas`).

**O que ele quer:**

- **Ver sempre o próximo nível do número mágico de cada ativo**, como um nível de XP.
  - Nível 1: a média de proventos de um mês compra 1 cota.
  - Nível N: a média de proventos compra N cotas por mês.
- **Exemplo dado:** a ação custa R$ 10 e rende R$ 10 por mês, na média. O nível 1 está batido, porque dá para comprar uma ação por mês; o próximo é o 2.
- **Níveis seguintes, como ele disse:** 1, 2, 5, 10, 15, 20, 25, 100 "e assim sucessivamente".
- **Exemplo de uso:** "No ALZR11, quero poder comprar 10 cotas todo mês. Quanto falta, considerando a média?"

**Proposta, a confirmar com o dono:**

- **A conta.** Hoje o número mágico é `preço ÷ rendimento por cota`. O nível N pede `N × preço ÷ rendimento por cota` cotas. O que falta é `cotas do nível − cotas que tenho`, mostrado em cotas e em reais (`× preço`).
  - O preço é o mesmo usado hoje: a cotação quando ela está ligada, senão o preço médio.
  - O rendimento por cota segue a mesma base escolhida na tela: média do ano, último rendimento ou 12 meses.
- **Escada de níveis.** Fixa e igual para todos os ativos. O dono listou 1, 2, 5, 10, 15, 20, 25 e 100. Falta confirmar se entre 25 e 100 entram 50 e 75, e o que vem depois de 100.
- **Na tela, por ativo:**
  - o nível atual;
  - uma barra até o próximo nível;
  - o que falta, em cotas e em reais;
  - a opção de escolher um nível-alvo (no exemplo, 10 no ALZR11).
- **Integração.** O nível-alvo pode virar uma etapa das metas por ativo que já existem, e entrar no "Tenho um valor para aportar".
- **Cuidados:**
  - Rendimento zero ou sem histórico: sem nível, como hoje.
  - É uma meta pessoal pela média passada, não uma promessa de renda. O texto da tela tem que dizer isso.

## O que falta

**Sem depender do dono:** conferência dos proventos pelo Yahoo, cotações do Tesouro Transparente, marcação na curva da renda fixa, day trade no motor de posição, visão consolidada da família, passkeys e rotação da chave mestra, anexos de comprovantes e os achados abertos em [plans/2026-12-07-revisao-projeto.md](plans/2026-12-07-revisao-projeto.md).

**Depende do dono** ([pendências](plans/2026-12-07-pendencias.md)): decisões D1 a D4 (gasto "para terceiros", média de gasto da reserva, retenção da auditoria, segunda cópia do backup); IRPF do aluguel (M1); arquivo de Posição da B3 (M2); CSV de corretora estrangeira (M3); recibos (M4); IR no exterior (M5); domínio e HTTPS para o túnel e as notificações (M6); Pluggy e IA (M7); série do IFIX (M8); nota de aluguel para conferência (M9).

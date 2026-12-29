# O que já foi entregue

Histórico por fase, com a data do merge, até 2026-12-24 (versão 1.115.0). Daí em diante, veja o `CHANGELOG.md`. O que falta está no [roadmap](roadmap.md).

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
- Cotações e índices: ✅ CDI (2026-11-19, ADR 0005), IPCA (2026-12-01, ADR 0015) e PTAX (2026-12-04, ADR 0016) do Banco Central. Preços do Tesouro Transparente (2026-12-08, #201). Falta: brapi (opcional, plano pago).
- ✅ Proventos recebidos (manual e Excel de Movimentação), com indicadores, ranking e yield on cost. Proventos automáticos estimados dos anúncios da B3 (2026-11-24, ADR 0011). Conferência com o Yahoo (2026-12-10, #212) e gravar o que ela acha (2026-12-15, ADR 0025).
- ✅ Auditoria de mudanças (`audit_events`) visível em Conta.
- ✅ Patrimônio e rentabilidade: rentabilidade ponderada no tempo contra CDI, IPCA e Ibovespa (2026-12-01, ADR 0015), dólar e S&P 500 (2026-12-05); carteira inteira em reais, com o dólar pela PTAX de cada dia (2026-12-08, ADR 0019); patrimônio total em reais pela PTAX (2026-12-04); patrimônio mês a mês (2026-12-05).
- ✅ Central financeira F1 (2026-11-29, ADR 0014): contas, extrato OFX, categorias com regras, transferências e resumo do mês. Visão consolidada: patrimônio líquido, taxa de poupança, reserva em meses e proventos × gastos (2026-11-30).
- ✅ Edição dos lançamentos importados e troca de código de-para (2026-11-29, ADR 0013).

## Fase 2: Fiscal + finanças avançadas

- ✅ Apuração mensal de IR por categoria, prejuízo a compensar e DARF (2026-11-21, ADR 0007). DARF pago, situação de cada mês e avisos (2026-11-23). Day trade no motor de posição e na apuração (2026-12-09, #208). Exterior (Lei 14.754/2023): apuração anual em dólar e em reais, com a PTAX de cada data, perda levada adiante e o imposto pago lá fora que abate (2026-12-18, caso exterior-001). Decisões do dono em 2026-12-18: o imposto pago nos EUA abate, dia sem PTAX usa a última disponível, custo sem atualização dos bens (dúvidas 27 a 29). Bens e Direitos do exterior na aba Exterior: grupo 03, código 01, com o país e o custo em reais de cada compra pela PTAX de venda do dia (decisão do dono, dúvida 10; caso exterior-002). Dúvidas 3, 6, 7, 12, 14 e 26: mantidas como estão por decisão do dono; renda fixa e Tesouro pelo valor aplicado em 31/12, com o resgate parcial pelo custo proporcional (dúvida 11, caso irpf-007); JCP pelo ano do crédito, com a aprovação da B3 guardada a cada busca (dúvida 18, caso jcp-002, migração 0053); o JCP a receber em 31/12 vira lembrete sem código (dúvida 30).
- ✅ IRPF anual: Bens e Direitos e rendimentos com "copiar descrição" (2026-11-21). Pacote para o contador em HTML (2026-12-05). Ficha por ativo: tabela comparativa, campos do programa para copiar, CNPJ e razão social do Cadastro (lista fixa, CVM, B3), proventos do ano por código e histórico de 31/12 por ano (2026-12-18, caso irpf-006). Bens e Direitos do exterior e valor da renda fixa também feitos (dúvidas 10 e 11, 2026-12-18; ver a Fase 2 acima).
- ✅ Notas de corretagem SINACOR em PDF: taxas exatas, várias de uma vez e o IRRF da nota na apuração (2026-12-04 e 2026-12-05, ADR 0017).
- ✅ Notas de empréstimo (aluguel de ações): contratos, rendimento por ano e por ativo em 12 meses, prazos na Agenda (2026-12-05 a 2026-12-06). Falta: imposto e IRPF do aluguel (depende de M1; conferência do resumo, M9).
- ✅ Cartão (F2, 2026-11-30): faturas pelo fechamento, pagamento como transferência, parcelas previstas e planilha CSV/XLSX.
- ✅ Orçamento por grupos pela receita do mês (estilo AUVP, item 1; 2026-12-21): a pessoa cria os grupos, a % e as categorias; meta = % da receita real do mês.
- ✅ Cartões do topo do Orçamento (AUVP, item 2; 2026-12-22): receita, gasto e o que sobrou ou faltou no mês.
- ✅ Lançamentos de Finanças com "Mostrar mais" (50 por vez; AUVP, paginação; 2026-12-22).
- ✅ Retrospectiva anual do dinheiro do dia a dia, no Relatório anual (AUVP; 2026-12-22): totais, mês a mês, destaques e maiores categorias do ano.
- ✅ Lançamentos recorrentes (AUVP; 2026-12-22): a pessoa cadastra o que se repete (aluguel, internet, assinaturas) e a cada mês confirma com um toque, lança com outro valor (que já abre com a média dos últimos lançamentos do modelo, 2026-12-22) ou pula; nada é lançado sozinho. O extrato importado depois não duplica o que o recorrente já lançou (2026-12-22): a linha parecida fica de fora, com a opção de importar mesmo assim. As ocorrências ainda em aberto aparecem na Agenda, no Resumo da semana e nos Próximos 7 dias da Visão geral, só para ler (2026-12-22). A Previsão também os lê (2026-12-22): coluna própria nos 12 meses e no saldo projetado, e a previsão que um recorrente cobre deixa de contar naquele mês. Os "Gastos que voltam" do histórico também viram recorrente com um clique (com o dia e a conta da cobrança mais recente), e o que um recorrente já cobre deixa de ser sugerido (2026-12-22). O "previsto acima" do orçamento compara só as categorias que têm orçamento, e o gráfico dos 12 meses divide a coluna do mesmo jeito (2026-12-22).
- ✅ Finanças F3: orçamento × gasto com aviso (2026-12-01), previsões "a cada N meses" e saldo projetado de 12 meses (2026-12-02), tela completa de regras e sugestões pelo histórico (2026-12-02), calendário de gastos e limite do cartão (2026-12-02), importação de vários extratos (2026-12-04), etiquetas e marca "conferido" (2026-12-05), lista de lançamentos sempre de um mês (2026-12-07).
- Categorização com LLM opt-in (depende de M7).

## Fase 3: Família e planejamento

- ✅ Família (2026-12-05, ADR 0018): compartilhar uma carteira, só para ver, com outra conta; convite de cadastro de uso único gerado pelo administrador, com lista e revogação (2026-12-06). Visão consolidada da família, somando o que foi compartilhado (2026-12-09, ADR 0021); a família vê os totais de Finanças (2026-12-15, ADR 0026).
- Pluggy/Open Finance, opt-in: feito em 2026-12-27 (ADR 0046).
- ✅ Metas: reserva de emergência (2026-11-19), rebalanceamento por classe e por ativo (2026-11-19), metas de patrimônio e renda passiva (2026-12-04), número mágico e metas por ativo em etapas (2026-12-05), objetivos com nome e prazo (2026-12-05) e simulador de meta e de "viver de renda" (2026-12-01 e 2026-12-05). Revisão anual das premissas (2026-12-07).
- ✅ Distribuição automática das metas por ativo (2026-12-23): na janela "Metas dos ativos", dividir igualmente ou pelo valor atual; só preenche os campos, a pessoa confere e salva.
- ✅ Excluir uma compra ou venda na própria janela Corrigir, da tela do ativo e da central de inconsistências (2026-12-23); antes só dava em Compras e vendas.
- ✅ Atual × meta na Distribuição da carteira (2026-12-23): duas roscas (hoje e meta) e tabela com valor, meta e quanto falta ou sobra, por tipo e por ativo de uma classe.
- ✅ Excluir um evento importado, como a subscrição que veio do extrato da B3 (2026-12-23): sai um a um, importar de novo não o traz de volta e "Trazer de volta" o devolve.
- ✅ Faixa de preço em Oportunidades (2026-12-23): média, mínima e máxima dos últimos 30, 60, 90 e 120 dias ao lado do PM e do teto ([plano](plans/2026-12-23-faixa-de-preco.md)).
- Despesas dedutíveis no IRPF: as etiquetas juntam o que a pessoa marcou, sem classificar (recibos dependem de M4); anexos de comprovantes cifrados (2026-12-09, #211).
- ✅ LGPD: exportar e apagar os dados (2026-11-16). Acesso remoto via Cloudflare Tunnel + Access: falta (depende de M6; `TRUST_CLOUDFLARE_IP` já existe, desligado).
- ✅ Backup diário cifrado (age), retenção 7/4/12 e teste de restauração (2026-11-23); aviso de backup atrasado (2026-12-05). Segunda cópia opcional fora do projeto (2026-12-09, #200, decisão D4).
- ✅ Segurança: rotação da chave mestra (2026-12-09, #200) e passkeys (2026-12-10, #213; no celular dependem do domínio com HTTPS, M6).

## Fase 4: Inteligência

- ✅ Análise da carteira (2026-11-19): evolução do valor, rankings, cotação × preço médio × preço teto e lista de acompanhamento; distribuição por setor, segmento e gestora (2026-11-28); composição e cascata do ganho (2026-12-01); concentração com limites por ativo e classe (2026-12-05, no servidor em 2026-12-06), exposição ao dólar (2026-12-06), FGC por banco emissor (2026-12-05) e onde está o dinheiro por instituição (2026-12-06).
- ✅ Insights de gastos: "Gastos que voltam" e "Textos que se repetem" (2026-12-02), o que mudou por categoria e o mês em poucas palavras no Fechamento do mês (2026-12-01, 2026-12-04 e 2026-12-06).
- ✅ Agenda de proventos: anunciados e projeção de 12 meses (2026-12-04), com os anunciados separados do lançado e do estimado na projeção (2026-12-08, ADR 0011); Agenda de vencimentos (DARF, faturas, proventos, renda fixa, aluguel) com arquivo de calendário (2026-12-05).
- Notificações push no PWA (depende de M6: o push exige HTTPS). O manifesto e os ícones já existem e Conta tem o cartão "Instalar no celular" (2026-12-23); instalar no celular de verdade também depende do endereço https (M6).
- ✅ Privacidade neste navegador (2026-12-24): abrir sempre com os valores ocultos e sair sozinho depois de ficar parado. Falta a lista "Aparelhos conectados" e a sessão que renova (E4b).

- ✅ Eventos da B3 com preço oficial e busca diária ([ADR 0048](adr/0048-precos-oficiais-dos-eventos.md)); rotina automática com Pendências, proventos e backup diários, pasta de notas e volta de empréstimo ([ADR 0049](adr/0049-rotina-automatica.md)) (2026-12-27).
- ✅ Central da Administração: requisições, erros, fontes externas, tarefas, banco e disco ([ADR 0050](adr/0050-central-da-administracao.md)) (2026-12-27).
- ✅ Relatórios com comparação (2026-12-27): o da família abre em frases e mostra a evolução; o Fechamento diz se o mês foi comum; a revisão do trimestre e o relatório anual comparam os proventos.
- ✅ Telas e fluxos (2026-12-27): textos na largura toda, saldos da renda fixa preenchidos pelo app, contas fixas criadas de uma vez e Finanças em Pendências ([plano](plans/2026-12-27-telas-e-fluxos.md)).
- ✅ Acerto com a pessoa, de onde saiu o dinheiro e caixinhas do Nubank (2026-12-28): um Pix paga vários gastos; cada gasto diz que renda o pagou; caixinhas com nome, saldo estimado e o total do banco ([plano](plans/2026-12-28-acerto-origem-caixinhas.md)).

## Primeiras prioridades, todas entregues

| #   | Ideia                                                                                           | Situação                                                                                                                                                                                                                                        |
| --- | ----------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Eventos corporativos do extrato de Movimentação (desdobro, grupamento, bonificação, subscrição) | ✅ 2026-11-19 (ADR 0004); custo de bonificação e subscrição informado à mão                                                                                                                                                                     |
| 2   | IR mensal: termômetro dos R$ 20 mil e DARF                                                      | ✅ 2026-11-21 (ADR 0007)                                                                                                                                                                                                                        |
| 3   | IRPF: Bens e Direitos prontos para copiar                                                       | ✅ 2026-11-21; exterior e renda fixa em 2026-12-18                                                                                                                                                                                              |
| 4   | Rentabilidade real contra CDI, IPCA, Ibovespa, dólar e S&P 500                                  | ✅ 2026-12-01, 2026-12-05 (ADR 0015) e carteira inteira em reais em 2026-12-08 (ADR 0019)                                                                                                                                                       |
| 5   | Renda fixa e Tesouro com indexador e vencimento                                                 | ✅ Pelo valor informado (2026-11-19), vencimento e taxa em texto (2026-12-05), indexador com projeção na curva e preço do Tesouro Transparente (2026-12-08, ADR 0020) e líquido estimado com IR, IOF e a Lei 15.588/2026 (2026-12-19, ADR 0027) |
| 6   | Patrimônio total em reais                                                                       | ✅ 2026-12-04 (ADR 0016)                                                                                                                                                                                                                        |
| 7   | Metas de patrimônio e renda passiva                                                             | ✅ 2026-12-04                                                                                                                                                                                                                                   |
| 8   | Agenda de proventos a receber                                                                   | ✅ 2026-12-04; anunciados na projeção em 2026-12-08                                                                                                                                                                                             |
| 9   | Notas de corretagem (PDF SINACOR)                                                               | ✅ 2026-12-04 (ADR 0017)                                                                                                                                                                                                                        |
| 10  | Central financeira: OFX, categorias, cartões, orçamento                                         | ✅ F1 2026-11-29, F2 2026-11-30, F3 2026-12-01 a 2026-12-07                                                                                                                                                                                     |
| 11  | Análise da carteira: concentração, setores, alertas                                             | ✅ 2026-11-19 a 2026-12-06                                                                                                                                                                                                                      |
| 12  | Família e celular                                                                               | Família ✅ 2026-12-05; manifesto e cartão "Instalar no celular" ✅ 2026-12-23; instalar no aparelho e avisos dependem de M6                                                                                                                     |
| 13  | Número mágico em níveis, como XP (pedido em 2026-12-11)                                         | ✅ 2026-12-11: níveis, próximo degrau, marco redondo e meta automática; nível-alvo e próximo nível no "Tenho um valor para aportar" em 2026-12-19                                                                                               |

### 13. Número mágico em níveis (XP)

Pedido do dono em 2026-12-11, para refinar o número mágico e as metas por ativo (`/metas`).

**O que ele quer:**

- **Ver sempre o próximo nível do número mágico de cada ativo**, como um nível de XP.
  - Nível 1: a média de proventos de um mês compra 1 cota.
  - Nível N: a média de proventos compra N cotas por mês.
- **Exemplo dado:** a ação custa R$ 10 e rende R$ 10 por mês, na média. O nível 1 está batido, porque dá para comprar uma ação por mês; o próximo é o 2.
- **Níveis seguintes, como ele disse:** 1, 2, 5, 10, 15, 20, 25, 100 "e assim sucessivamente".
- **Exemplo de uso:** "No ALZR11, quero poder comprar 10 cotas todo mês. Quanto falta, considerando a média?"

**Como ficou (escada confirmada pelo dono em 2026-12-11, opção A):**

- **A conta.** Hoje o número mágico é `preço ÷ rendimento por cota`. O nível N pede `N × preço ÷ rendimento por cota` cotas. O que falta é `cotas do nível − cotas que tenho`, mostrado em cotas e em reais (`× preço`).
  - O preço é o mesmo usado hoje: a cotação quando ela está ligada, senão o preço médio.
  - O rendimento por cota segue a mesma base escolhida na tela: média do ano, último rendimento ou 12 meses.
- **Escada de níveis.** Fixa e igual para todos os ativos: 1, 2, 3 … 10, depois 15, 20, 25, 50, 100 e de 50 em 50. Ao lado, o **marco redondo** (1 a 5, 10, 15, 20, 25, 50, 100…): no ALZR11 no nível 6, o próximo nível é 7 e o marco redondo é 10, cada um com quanto falta investir.
- **Meta automática.** Sem meta manual, a meta do ativo é o próximo nível; a manual continua valendo e, removida, volta a automática.
- **Na tela, por ativo:**
  - o nível atual;
  - uma barra até o próximo nível;
  - o que falta, em cotas e em reais;
  - a opção de escolher um nível-alvo (no exemplo, 10 no ALZR11).
- **Integração.** O nível-alvo pode virar uma etapa das metas por ativo que já existem, e entrar no "Tenho um valor para aportar".
- **Cuidados:**
  - Rendimento zero ou sem histórico: sem nível, como hoje.
  - É uma meta pessoal pela média passada, não uma promessa de renda. O texto da tela tem que dizer isso.

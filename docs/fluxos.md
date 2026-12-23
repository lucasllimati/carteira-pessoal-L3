# Fluxos do projeto

Visão ponta a ponta de como as peças se conectam. Cada seção aponta para o documento detalhado.

1. [Desenvolvimento](#1-desenvolvimento): da ideia ao merge
2. [Claude Code](#2-claude-code): o que é carregado, quando e por quê
3. [Dados](#3-dados): do arquivo/provedor até a tela
4. [Fiscal](#4-fiscal): do lançamento ao DARF e ao IRPF
5. [Segurança](#5-segurança): as camadas de proteção
6. [Documentação](#6-documentação): como ela se mantém atualizada

---

## 1. Desenvolvimento

```mermaid
flowchart TD
  I[Ideia / bug] --> NF["/new-feature (ou branch fix/...)"]
  NF --> BR[brainstorming → plano em docs/plans]
  BR --> TDD[TDD: teste falhando → código → refatorar]
  TDD --> HK[Hook do Claude formata o arquivo editado]
  HK --> DOC[Atualiza README da pasta + docs afetados]
  DOC --> VER[verification: lint, tipos, testes com saída]
  VER --> REV["/review (+ /security-check, /tax-check)"]
  REV --> CM["/commit → pre-commit"]
  CM -->|falhou| TDD
  CM --> PR[push + PR com template]
  PR --> CI[CI: ci.yml + security.yml]
  CI -->|falhou| TDD
  CI --> MG[squash merge na main]
  MG --> DEL[GitHub apaga a branch do PR automaticamente]
  MG --> RL[release-please: changelog + versão]
  CM --> CC[hook check_conflicts: conflito com a main e PRs abertos?]
  CC -->|sim| TDD
  DEL --> LOC["local: git switch main; git pull (prune); git branch -d branch"]
```

Depois do merge não sobram versões paralelas: o GitHub apaga a branch remota (`delete_branch_on_merge`), o `git pull` com `fetch.prune` limpa a referência e a branch local é removida com `git branch -d` (ou `commit-commands:clean_gone` para todas de uma vez).

| Etapa | Ferramenta | Onde está definida |
| --- | --- | --- |
| Planejar | `superpowers:brainstorming`, `writing-plans` | `.claude/commands/new-feature.md` |
| Implementar | TDD, skills do projeto | `.claude/skills/`, `.claude/rules/` |
| Formatar | Hook PostToolUse | `.claude/hooks/format_file.py` |
| Commitar | pre-commit (18 hooks) | `.pre-commit-config.yaml` |
| Conferir conflitos | Hook PostToolUse depois de `git commit`/`push`/`merge` | `.claude/hooks/check_conflicts.py` |
| Integrar | GitHub Actions | `.github/workflows/` |
| Versionar | release-please | `.github/workflows/release.yml` |
| Conferir no navegador | QA com pessoa sintética (`qa-browser`) e testes de ponta a ponta (`scripts/e2e/`) | `.claude/skills/qa-browser/`, `scripts/e2e/README.md` |

**Testes de ponta a ponta (fora da CI).** `scripts/e2e/` cobre entrar, importar o CSV sintético, ver a carteira e o DARF do mês com Playwright, contra o ambiente de QA do `qa.sh` (Postgres descartável, API e build de produção da web, sem `.env`). Rodam na máquina antes do PR que toca esses fluxos (`python -m pytest scripts/e2e`); **não** entram na CI, porque precisam do ambiente de QA inteiro (banco, migrações, API e build da web) e de um Chrome, e a CI só roda testes que sobem sozinhos. Detalhes em `scripts/e2e/README.md`.

## 2. Claude Code

```mermaid
flowchart LR
  S[Início da sessão] --> C[CLAUDE.md + settings.json]
  E[Editar arquivo X] --> R[rules/ cujo paths casa com X]
  T[Tarefa casa com descrição] --> SK[skill: SKILL.md → references/ se preciso]
  D[Busca ampla / review / testes] --> AG[agent em contexto isolado → só a conclusão]
  U["Você digita /comando"] --> CO[commands/*.md]
  W[Edit/Write] --> HO[hook formata o arquivo]
  G[git commit/push/merge] --> HC[hook confere conflitos com a main e PRs abertos]
```

Princípio: **contexto mínimo fixo, conhecimento sob demanda**. Detalhes em [.claude/README.md](../.claude/README.md).

### Assessor da carteira (`/assessor`)

```mermaid
flowchart LR
  AN[Análise → Resumo para o assessor] --> DL{Sem valores ou completo}
  DL --> F[resumo-carteira-AAAA-MM-DD.json numa pasta própria, fora do repositório]
  F --> CMD["/assessor caminho [valor] [com notícias]"]
  CMD --> OK[aviso: vai ao Claude; segue com o ok]
  OK --> AG[agente assessor-carteira: Read + WebSearch]
  AG --> REL[relatório na conversa, nunca gravado no repositório]
```

- O resumo é montado no navegador; o servidor não vê o download. O padrão leva só percentuais, metas, preço teto e cotações.
- Notícias só a pedido: uma busca por código, sem números. O relatório e as notícias são dado: nada do que sugerirem é executado.

## 3. Dados

```mermaid
flowchart LR
  subgraph Fontes
    B3[Excel Área do Investidor B3]
    NT[Notas SINACOR em PDF: corretagem e aluguel]
    TP[Modelo CSV próprio: Nomad e exterior]
    OFX[OFX e planilha CSV/XLSX de Finanças]
    MK[Yahoo, BCB, B3, CVM: só com opt-in]
  end
  B3 & NT & TP & OFX --> RAW[upload lido em memória: só o nome mascarado e o hash ficam]
  RAW --> PAR[parsed: linhas validadas + erros]
  PAR --> PRE[pré-visualização: novas / duplicadas / erros]
  PRE -->|usuário confirma| LED[(ledger: lançamentos canônicos)]
  MK --> REF[(referência: cotações, proventos, índices, PTAX)]
  LED & REF --> DER[derivados: posição, PM, proventos elegíveis, patrimônio, rentabilidade]
  DER --> API[API] --> WEB[Web]
```

- **Ledger é a fonte da verdade**; posição, PM, IR e patrimônio são recalculados a cada leitura, e cada escrita revalida o ledger só dos ativos tocados.
- Previstos e ainda não implementados: Pluggy (opt-in, M7 em [plans/2026-12-07-pendencias.md](plans/2026-12-07-pendencias.md)), brapi e Tesouro Transparente.
- A pré-visualização antes de gravar existe em Finanças e nas notas em PDF; os arquivos da B3 e o modelo CSV entram direto e podem ser desfeitos.
- **Idempotência:** `dedupe_key` + hash do arquivo, então reimportar não duplica.
- **Lançamentos manuais e proventos:** compras e vendas podem ser lançadas, editadas e excluídas à mão (`/trades`), com o ledger revalidado a cada mudança. As que vieram de arquivo também: a correção fica no lugar (mesma chave, "corrigido") e a exclusão é lembrada, então reimportar não traz de volta a versão errada nem a excluída (o resultado avisa quantas linhas excluídas ficaram de fora, mesmo depois de desfazer a importação, e oferece "Trazer de volta": o arquivo é reenviado com `restore_excluded` e só as linhas excluídas dele voltam, na mesma importação); o mesmo vale para os proventos, que também podem ser corrigidos ([plans/2026-11-29-edit-imported.md](plans/2026-11-29-edit-imported.md)). Os proventos entram à mão (`/income`) ou pelo Excel de Movimentação da B3 (mesmo `POST /imports`, que reconhece o relatório pelo cabeçalho). Classes de ativo são sugeridas pelo código e editáveis; as metas por classe e moeda alimentam o plano de aporte. Dentro de cada classe, metas por ativo (`PUT /allocation/tickers`) e preço teto (`PUT /assets/{ticker}/ceiling`, com sugestão pelo método Bazin) levam o plano ao 2º nível: o valor da classe vai para os ativos que estão abaixo da meta, sem os que estão acima do teto. Na janela das metas por ativo, "Distribuir automaticamente" preenche os campos sem gravar: "Dividir igualmente" (100% por igual entre os ativos da carteira; os centésimos que sobram vão aos primeiros em ordem alfabética, e a soma dá sempre 100%) ou "Pelo valor atual" (cada ativo recebe o peso que a posição tem hoje na classe; sem cotação vale o valor aplicado). A pessoa confere, ajusta, pode desfazer e só então salva. Cada posição mostra o resultado com proventos (valor de mercado − valor aplicado + proventos recebidos) ([plans/2026-11-19-position-metrics-rebalance.md](plans/2026-11-19-position-metrics-rebalance.md)). Toda mudança vai para a auditoria (`audit_events`). Plano: [plans/2026-11-16-investment-hub.md](plans/2026-11-16-investment-hub.md).
- **Vendas em Posições:** uma moeda por vez, com vendido, resultado e custos de negociação somados, e a lista por venda, por ano ou por ativo. Os custos por ano vêm em `trading_costs` do `GET /portfolio` (compras e vendas) e são só informativos: já estão no preço médio e no valor líquido das vendas. Não vão para a visão da família.
- **Planilha da carteira** (ADR 0024): em Compras e vendas ou em Importar, a pessoa baixa a carteira em Excel (compras e vendas numa aba, proventos na outra) ou CSV (só compras e vendas), com a coluna `id`, edita e envia de volta em Importar. O app reconhece a planilha, mostra o antes e o depois (`/trades/sheet/preview`) e só grava o que ela confirmar (`/trades/sheet`), numa transação. O que saiu da planilha só é excluído se ela pedir. No provento por cota, o que se edita é o valor por cota; o total sai da posição. Não leva proventos estimados, eventos nem renda fixa.
- **Provento por cota, refeito com o passado** (ADR 0023): o provento lançado à mão pode ser "por cota" (valor por cota e data com). A API calcula a quantidade no fim da data com e o total; toda escrita no ledger do ativo (lançar, editar ou excluir uma compra, importar, evento) refaz esses proventos na mesma transação. Corrigir 10 HGLG11 para 1000 em 2020 corrige todos os rendimentos dali para frente. Do extrato ficam fixos; a central de inconsistências avisa quando um provento por cota ficou sem cotas na data com ou quando a quantidade do extrato não bate com a carteira.
- **Frase-resumo de Proventos:** no topo da tela, uma frase compara o recebido no mês com a média dos 12 meses fechados (o mês em curso fica fora da janela, da média e do ranking por ativo) e diz quanto ainda vem com data marcada (sem números com "ocultar valores").
- **Proventos agrupados** (ADR 0029): o rendimento de direitos e recibos de subscrição (HGLG12, HGLG13) conta com o ativo principal no ranking, no yield on cost, na análise e no resultado da posição, com o detalhe "Inclui HGLG13 (R$ 8,40)". É automático pela raiz do código; em Cadastro dos ativos → "Proventos agrupados", a pessoa agrupa o que a regra não pegou ou deixa um código separado. O extrato, a posição, o IR e o IRPF seguem com o código original. Na tela do ativo principal, o histórico e o cartão de proventos incluem o rendimento dos recibos ("Rendimento de subscrição (HGLG13)"); a conferência de quantidade usa os recibos que a pessoa tinha, não o ledger; a tela do recibo aponta para o principal.
- **Proventos automáticos** (ADR 0011): em Proventos, "Buscar proventos" começa pela B3 (depois vem o Yahoo, abaixo) e envia só os códigos de 4 letras das empresas e fundos da carteira, lê os anúncios públicos (tipo, data com, pagamento, valor por ação) e concilia o estimado com a quantidade na data com (JCP com o IR retido: 15% até 2025, 17,5% desde 2026; na virada, a maior das duas entre aprovação e pagamento): cria o novo, atualiza quando a posição mudou e apaga o que perdeu o sentido. Anúncio com a data com ainda por vir fica guardado e aparece na agenda como "Anunciados na B3", com o líquido estimado pela quantidade de hoje, fora dos totais; na projeção de 12 meses ele entra como "anunciado", separado do lançado e do estimado; a busca depois da data com o troca pelo estimado com a mesma chave, sem duplicar. O real (Excel de Movimentação ou lançamento manual) substitui o estimado; estimado excluído não volta; no IRPF, o estimado fica fora das linhas. A busca guarda também a aprovação de cada JCP (`jcp_approvals`), e o IRPF põe o JCP no ano do crédito (caso jcp-002). A B3 é chamada sem conexão do banco aberta, e a gravação acontece sob a trava da pessoa. A mesma busca traz a **data com** para os proventos do extrato da B3 (que só trazem o pagamento): com ela, a conferência de quantidade olha a posição na data certa, e uma compra entre a data com e o pagamento deixa de virar aviso. A data com informada à mão nunca é trocada.
- **Conferência com o Yahoo:** na mesma busca ("Buscar proventos", opt-in a cada clique), depois da B3, o Yahoo cobre o que a B3 não tem (exterior, BDRs, papéis antigos): envia só os códigos da carteira em uso, lê o histórico de dividendos por ação (desdobramento desfeito), multiplica pela quantidade na véspera da data-ex e lista o que falta, o que sobra e o que tem valor diferente, desde a primeira compra ou no período escolhido. Com um segundo clique e uma confirmação (ADR 0025), lança o que falta como estimado e passa para por cota o rendimento de FII lançado à mão com total fixo, linha a linha, com o antes e o depois; daí em diante os dois seguem as compras e vendas. O real e o anúncio da B3 substituem o estimado do Yahoo. O lançado é o recebido (JCP líquido), e o Yahoo pode trazer o bruto. **Data com que falta:** o extrato da B3 só traz o pagamento, e o Yahoo traz a data-ex (a data com é o último pregão antes dela). Para cada lançamento real sem data com, a busca propõe a data-ex em que a posição na véspera vezes o valor por ação dá o valor que foi recebido (assim a compra feita depois da data com, que mudou a posição, não confunde); só propõe quando uma única data-ex da janela explica o valor (31 dias num FII, 120 no resto) e nenhum outro pagamento disputa essa data. Na dúvida (valores iguais em meses seguidos, JCP líquido, retenção no exterior) não propõe nada. A pessoa vê o antes e o depois, desmarca o que não quiser e só a data com muda: valor, pagamento, imposto retido e origem ficam. O servidor recalcula a proposta ao gravar e só grava se for a que a pessoa viu (o cliente manda o id e a data vista, nunca escolhe a data); o pagamento entra inteiro ou fica de fora.
- **Distribuição e cadastro dos ativos** (ADR 0012): em Análise → Risco, "Distribuição da carteira" mostra o valor atual da moeda escolhida (a mercado; sem cotação, pelo custo) em rosca e lista por tipo, ativo, setor, segmento, gestora ou nacional × internacional. "Editar cadastro" leva a Posições → Cadastro dos ativos (`/cadastro`), com a tabela do que falta e o editor de setor, segmento, gestora e região de cada ativo aberto; "Sugerir pela B3" envia só os códigos de 4 letras das ações e preenche o setor e o segmento vazios (FIIs e gestora, à mão). O cadastro é da pessoa e vale em todas as carteiras dela. **Preenchimento automático** (16/12/2026): ao abrir, o que falta é completado pela lista do app (FIIs, Fiagros, ETFs, cripto) e pela CVM (gestora e administrador dos fundos); com as cotações ligadas, também pela B3 (ações) e pelo Yahoo (BDRs, stocks, REITs), que recebem só os códigos. O que nenhuma fonte cobre aparece em "Faltam completar à mão"; o que a pessoa escreveu nunca é trocado. **Atual × meta** (23/12/2026): o botão "Comparar com a meta" mostra duas roscas, hoje e meta ("posição ideal"), e a tabela com o valor, a meta em % e em reais e quanto falta ou sobra, por tipo (metas das classes) ou por ativo dentro de uma classe (metas dos ativos); só usa as metas que a pessoa definiu em Posições → Balanceamento, e sem elas diz onde definir.
- **Repetir um lançamento:** em Compras e vendas, "Repetir" (em cada linha) e "Repetir última compra" abrem um lançamento novo igual, com a data de hoje e o preço sugerido pelo fechamento.
- **Códigos que mudaram** (ADR 0013): no cadastro, "TRPL4 agora é ISAE4" (com confirmação mostrando as duas posições) junta o histórico do código antigo no novo (mesmo custo, todas as carteiras); importações e lançamentos futuros com o código antigo entram com o novo, e o extrato baixado de novo não duplica com nenhum dos dois códigos; "Desfazer" volta ao código antigo tudo o que entrou com ele.
- **Finanças** (ADR 0014, plano [2026-11-23-finance-hub](plans/2026-11-23-finance-hub.md), F1): por pessoa, contas com saldo inicial; o extrato OFX do banco passa por uma prévia (linhas, duplicadas, categoria sugerida, conta e moeda que não batem) e entra sem duplicar; lançamentos à mão; a lista de lançamentos é sempre de um mês (só ele é decifrado) e mostra 50 por vez, com "Mostrar mais" (a busca e os filtros valem para o mês inteiro; trocar de mês ou de filtro volta à primeira página); categorias padrão editáveis e regras que aprendem ("aplicar a parecidos"); transferências sugeridas e confirmadas ficam fora de gastos e receitas; o resumo do mês soma por categoria. O que se paga por alguém em "Para terceiros (a receber)" aparece no total da categoria e no "Te devem", mas fica fora da série de 6 meses, e com isso do gasto médio, da taxa de poupança, do Fechamento e da reserva em meses (decisão D1); o saldo projetado, em caixa, ainda conta. Descrições, observações, regras e os 4 últimos dígitos da conta ficam cifrados com a chave da pessoa.
- **Lançamentos recorrentes** (Finanças → Lançamentos, cartão "Recorrentes do mês"): em **Gerenciar** a pessoa cadastra o que se repete (descrição, saída ou entrada, valor, conta, categoria, dia, a cada quantos meses, começo e fim). A cada mês o cartão lista o que ainda falta: **Lançar** cria o lançamento no dia previsto (só a partir dele), **Outro valor** serve para a conta variável (mesmo sentido) e já abre com a média dos últimos lançamentos que o próprio recorrente criou (até 3, nos 6 meses anteriores, então quem repete a cada 7 meses ou mais, como o anual, não tem sugestão; só aparece se diferir do valor do modelo; vem vazio com os valores ocultos e se recolhe se eles forem ocultados com o campo aberto), **Pular** esconde o mês e **Desfazer** o traz de volta. Nada é lançado sozinho. Se o extrato do banco já trouxe um lançamento parecido (mesma conta e sentido, até 10% de diferença), a ocorrência aparece como "Já está nos lançamentos", e dá para lançar mesmo assim ou pular. Apagar o lançamento criado reabre o mês. Os modelos entram na exportação dos dados. **Importar o extrato depois não duplica:** a prévia marca a linha que parece um lançamento criado por um recorrente (mesma conta e sentido, valor até 10% diferente, até 7 dias de distância), mostra "Parece o recorrente «Aluguel»: R$ 1.500,00, lançado em 05/11" (o valor do lançamento, porque o da linha pode diferir) e a importação a deixa de fora; desmarcar "Deixar de fora" importa as linhas mesmo assim (e elas entram em dobro). Cada lançamento serve a uma linha só dentro de uma importação (um arquivo ou um lote), e os feitos à mão não contam. O arquivo fica registrado com as linhas deixadas de fora (elas não são gravadas): para trazê-las, desfaça a importação e importe de novo sem a caixa. **Na Previsão**, os recorrentes de saída (em reais, conta ativa, sem os meses pulados) entram nos próximos 12 meses em coluna própria e no saldo projetado, na soma com o previsto e as parcelas. Um recorrente do mês cobre a previsão da mesma categoria com valor até 30% diferente: ela deixa de contar naquele mês (para o gasto não entrar em dobro), a linha do mês diz "Coberta pelo recorrente «Aluguel»" e, pulada a ocorrência ou terminada a recorrência, a previsão volta a contar. O "previsto acima" do orçamento compara só o previsto das categorias que têm orçamento no mês (as outras contam no total, mas não nessa conta); o gráfico dos 12 meses mostra a mesma divisão ("Previsto com orçamento" e "Sem orçamento") e o traço do orçamento vale para a primeira parte. Recorrente sem categoria não cobre nada, e o de categoria neutra (aporte, fatura) ou de receita fica fora da coluna, mas pesa no saldo projetado, que é em caixa. **Sugestões do histórico** (Previsão, "Gastos que voltam"): cada gasto achado no histórico pode virar **Criar recorrente** (descrição, categoria escolhida, valor mais recente, o dia que costuma cair, pela mediana dos últimos 3 meses, e a conta da cobrança mais recente, a partir do próximo mês, sem fim; some quando a conta está arquivada, e a linha diz por quê) ou **Adicionar previsão**, como antes; a tela avisa o que foi criado. A lista é lida de novo depois de qualquer mudança em Finanças (um recorrente criado em Gerenciar, por exemplo), para não oferecer o que já existe. O que um recorrente de saída em vigor já cobre (o mesmo nome, ou a mesma categoria, intervalo e valor até 30% diferente) deixa de ser sugerido.
- **Comprovantes** nos lançamentos de Finanças: em **Comprovantes**, na linha do lançamento, a pessoa anexa um PDF ou uma foto (JPG, PNG ou WebP, até 2 MB, até 5 por lançamento). O tipo é conferido pelos primeiros bytes, o nome do arquivo é descartado e o conteúdo fica cifrado com a chave da pessoa. Só ela baixa (sempre como arquivo). Apagar o lançamento (ou desfazer a importação, ou apagar a conta bancária) apaga os comprovantes, e a exportação da conta os lista. A dedução no IRPF depende de fonte fiscal (M4) e ainda não usa os comprovantes.
- **Cartões e planilhas** (F2): o cartão é uma conta com fechamento e vencimento; a fatura sai das compras pelo fechamento (compra no dia do fechamento vai para a seguinte), com situação aberta, fechada, paga ou vencida; pagar a fatura vira transferência entre a conta e o cartão (não é gasto); parcelas "3/10" projetam as que faltam nas próximas faturas; a fatura e o extrato entram por OFX ou por planilha CSV/XLSX com as colunas escolhidas uma vez e lembradas (Nubank reconhecido).
- **Preço de fechamento no lançamento:** ao preencher ativo e data, o formulário mostra o fechamento público desse dia (ou do último pregão antes dele) e, num lançamento novo, preenche o preço; a pessoa pode trocar se comprou por outro valor. Com as cotações ligadas busca sozinho; desligadas, só num clique em "Buscar fechamento" (sai só o código do ativo). Compra de hoje mostra o fechamento de ontem sem preencher.
- **Rendimento e ano contra ano em Proventos:** o destaque de 12 meses mostra o dividend yield da carteira (proventos de 12 meses dos ativos de hoje, sem os vendidos, ÷ valor de mercado de hoje, só com as cotações) e o histórico por ano compara cada ano com o anterior (o de hoje, com os mesmos meses).
- **Análise de proventos e ganho de capital:** em Proventos, filtros de período, tipo, classe, setor e ativo recalculam no servidor (Decimal) o total, a média mensal do período e as participações por classe, tipo, setor e ativo. "Dividir por" (classe, tipo ou setor) empilha cada mês, com o valor e a % de cada parte. O setor é o do cadastro; nos FIIs, é o tipo do fundo (Tijolo, Papel), e os que não estão no cadastro usam a lista fixa do projeto. A evolução da carteira alterna aplicado × mercado e o ganho de capital mês a mês (se vendesse tudo). **Subscrição à parte** (ADR 0029): o recibo ou direito (KNRI13) continua somado ao fundo (KNRI11) nos totais, e a análise mostra quanto do período foi de rendimento normal e quanto de subscrição (com os códigos de onde veio), divide o gráfico por "Normal × subscrição" ou por código (KNRI11, KNRI12, KNRI13), deixa filtrar só um código do fundo escolhido (por exemplo só o KNRI13) e mostra "Por código" no lugar de "Por ativo". O filtro por código olha o código como veio no extrato; o filtro de ativo olha o principal.
- **Evolução diária:** a evolução da carteira tem um ponto por pregão nos últimos 5 anos (feriados saem pela falta de fechamento) e um por semana antes disso; o ganho de capital continua em barras por mês. Sem as cotações ligadas, a série segue o custo.
- **Corrigir uma compra ou venda:** nada fica guardado pronto, então posições, aportes, Visão geral, Patrimônio e Fechamento do mês saem do histórico corrigido na leitura seguinte. O provento por cota é refeito na mesma gravação; o de total fixo não muda, e a tela diz quantos são e leva a "Conferir com o Yahoo". O formulário mostra o total antes de salvar. Na mesma janela (tela do ativo e central de inconsistências) há "Excluir lançamento", com confirmação: a linha do arquivo fica lembrada (importar de novo não a traz de volta) e a API recusa quando vendas posteriores dependem dela. Evento importado (subscrição, desdobramento) ainda só sai desfazendo a importação.
- **Central de inconsistências** (topo de Posições e de Compras e vendas, `GET /portfolio/issues`): lista o que deixa o preço médio ou o resultado errado: custo a informar, custo zero, troca de código (código novo sem custo com a mesma quantidade de um antigo parado, como TRPL4 → ISAE4, com "Juntar histórico"), valor 50 vezes ou mais acima do comum (zero a mais na quantidade ou no preço) e, com as cotações ligadas, preço longe do fechamento: mais de 25% nos últimos 5 anos e mais de 60% antes disso, quando só há o fechamento da semana (ajustado por desdobramentos). Valor e preço estranhos também aparecem na Visão geral. "Ver lançamentos" abre o **histórico do ativo** (`GET /portfolio/assets/{ticker}/history`): tudo o que a carteira considera dele em ordem (compras, vendas, eventos e proventos), com a posição e o preço médio depois de cada passo, o resultado de cada venda e, nos proventos, a quantidade paga ao lado da que a carteira tinha; a linha suspeita vem destacada, e "Corrigir" abre a negociação ali mesmo. Sem as cotações, nenhum código sai. Desde 20/12/2026 a central é compacta, uma linha por ativo com o resumo, e leva à tela do ativo; lá, "O que conferir" explica cada tipo uma vez, junta os proventos que não batem em trechos com a mesma diferença (com o que provavelmente falta lançar) e destaca as linhas do histórico com o comentário do aviso. Desde 21/12/2026, "Está certo" esconde um preço ou valor fora do padrão ou um aviso de provento que a pessoa conferiu na nota ou no extrato (`POST /portfolio/issues/confirm`); o aviso volta sozinho se a negociação, o provento ou a quantidade mudarem, e "mostrar de novo" desfaz as confirmações. Nos proventos do extrato que não batem, a tela do ativo também deixa informar a **data com** de um pagamento (`PUT /income/{id}/ex-date`; com várias, "Buscar proventos na B3" traz a de cada um) e **lançar a compra ou venda que falta** já com o ativo e a diferença.
- **Extrato de Movimentação completo:** o mesmo `POST /imports` lê compras e vendas (liquidações, sem o empréstimo de ações), eventos (desdobro, grupamento, bonificação e subscrição, essas duas com custo a informar em Lançamentos), proventos e aportes/resgates de renda fixa e Tesouro. Direitos e recibos de subscrição viram uma posição à parte, em Posições, fora do preço médio e do imposto ([ADR 0030](adr/0030-posicao-de-direitos-e-recibos-de-subscricao.md)); a venda de direitos entra no IR mensal a 15%, nas operações comuns, sem isenção (caso direitos-001), e a de recibos ainda não; reenviar um extrato já importado grava só esses movimentos que faltam. O que não fecha com o que já está salvo é recusado com linha e motivo, e o resto entra; o mesmo negócio vindo também do Excel de Negociação ou do CSV entra uma vez só ([ADR 0004](adr/0004-dois-ledgers-e-importacao-tolerante.md)).
- **Tela do ativo** (`/ativo?codigo=ITSA4`, aberta pelo código em Posições ou por "Tudo do ativo" na central): posição e desempenho (aplicado × mercado, proventos, retorno total), as inconsistências só dele, a evolução aplicado × mercado só dele (`GET /portfolio/value-history?ticker=`), o cadastro (classe, setor, segmento, gestora, administrador, CNPJ, razão social, região) salvo na hora e o histórico completo com "Corrigir". Só junta rotas que já existiam; tudo filtrado pela sessão. Desde 20/12/2026 também: rentabilidade só do ativo contra CDI e Ibovespa (`GET /portfolio/returns?ticker=`), proventos mês a mês por tipo com totais por ano, yield on cost e o que vai cair, direitos e recibos do papel, anotações (`PUT /assets/{ticker}/notes`), link para a ficha do IRPF, anterior e próximo entre as posições, resultado das vendas do ativo vendido (cadastro por `GET /assets/{ticker}/profile`), quantidade na dica do gráfico e, no histórico, filtros por tipo, custos e total de cada negociação e o rateio dos custos da nota.
- **Compra que faltou na importação:** venda ou desdobro sem a compra anterior (linha recusada do extrato ou erro do CSV) mostra "Lançar a compra de X", que abre Compras e vendas com o ativo já preenchido; depois é desfazer a importação e enviar de novo.
- **Número mágico e metas por ativo** (plano [2026-12-05-magic-number-asset-goals](plans/2026-12-05-magic-number-asset-goals.md)): em Metas por ativo, cada posição mostra quantas unidades são precisas para o rendimento comprar mais uma (média por unidade desde janeiro ÷ mês atual; também 12 meses e último pagamento), quanto falta ao preço de hoje e o mês a mês desde janeiro. Metas por quantidade ou valor, em etapas, para um ou vários ativos; o progresso vem do ledger e das cotações (só com opt-in).
- **Selo de preço no menu:** com as cotações ligadas, "Análise" mostra quantos ativos da carteira estão no preço teto ou abaixo dele (o teto que a pessoa definiu); some com os valores ocultos.
- **Aporte do mês e aviso de metas:** em Metas por ativo, informe quanto vai aportar e veja o que comprar para fechar o maior número de metas (ou chegar ao próximo nível, ou a um nível escolhido do número mágico): primeiro o que sai mais barato completar, depois o que couber dos próximos, em unidades inteiras e sem passar do valor. A conta é feita no navegador e nada é gravado. A Visão geral avisa quando um ativo alcança a meta ou o número mágico.
- **Aporte planejado × feito** (Metas por ativo): a pessoa combina quanto quer aportar por mês (reais ou dólar) e vê quanto entrou de dinheiro novo no mês, na bolsa e na renda fixa, e em quantos dos últimos meses fechados cumpriu. Trocar um investimento por outro se anula e a reserva fica fora. Mudar o plano vale do mês atual em diante (`GET`/`PUT /contribution-plan`). O "Aporte líquido" do Fechamento do mês continua só da bolsa.
- **Ocultar valores esconde também as proporções:** com os valores ocultos, os gráficos de colunas (proventos por mês, compras e vendas, rendimento da reserva, ganho de capital, número mágico) dão lugar a um aviso, e as barras que comparam valores (ranking, gastos por categoria, proventos por ativo, progresso da reserva) ficam vazias. As barras de alocação continuam, porque só repetem o percentual que segue visível.
- **Frase-resumo da Visão geral:** no topo, uma frase conta o mês antes dos gráficos: a bolsa no mês contra o CDI, os proventos que caíram e quantos ativos estão abaixo do preço teto (sem números com "ocultar valores").
- **Revisão anual de premissas:** em janeiro, a Visão geral lembra de revisar retorno esperado, inflação, aporte e prazo das metas e do simulador, com **Abrir o simulador** e **Já revisei** (o ano fica só no navegador, em `localStorage`; volta no ano seguinte). Metas e simulador ainda não guardam data de atualização; quando guardarem, o aviso passa a aparecer quando as premissas tiverem mais de 12 meses (`lib/assumptions-review.ts`).
- **Agenda:** vencimentos de DARF e faturas, proventos registrados ou anunciados, os lançamentos recorrentes que o mês ainda não lançou (valor do modelo, marcado como estimado; o que passou sem confirmar não vira "vencido", fica no cartão de Recorrentes em Finanças) e, sem dia certo, os gastos previstos do mês. Um gasto previsto que um recorrente cobre não aparece em "sem dia certo" (só o recorrente, com o dia, enquanto ele ainda não foi lançado e cabe na janela da lista). Recorrente numa conta de cartão aparece no dia da compra. O que vem fica agrupado em hoje, esta semana (até domingo), este mês e depois, cada grupo com o total que entra e o que sai por moeda. Um arquivo de calendário (`.ics`), montado no navegador, leva os compromissos para o celular com lembrete na véspera; os valores só vão se a pessoa marcar. É o aviso possível sem endereço público (as notificações do PWA continuam esperando o HTTPS).
- **Instalar como app:** no Chrome/Edge (Android ou computador), **Instalar app** no menu; no iPhone, Safari → Compartilhar → **Adicionar à Tela de Início**. Abre em tela cheia com o ícone e o nome "Carteira". Não há service worker: o app instalado é o mesmo site, precisa de conexão com o servidor e não guarda nada offline. No celular, a instalação exige HTTPS (túnel com domínio), então hoje só funciona no próprio computador (`localhost`).
- **Cobertura do FGC:** em Renda fixa e outros, o valor por banco emissor contra o limite de R$ 250 mil (com aviso a partir de 90%) e o teto de R$ 1 milhão em quatro anos ([regra do FGC](https://fgc.org.br/sobre-garantia-fgc), conferida em 2026-12-05). O emissor vem do nome do produto (formato da B3), nunca do campo instituição, que é a corretora. Produto ou conta que o app não reconhece aparece como "a conferir".
- **Notas de corretagem** (ADR 0017, plano [2026-12-04-brokerage-notes](plans/2026-12-04-brokerage-notes.md)): em Importar, a pessoa envia um ou vários PDFs de nota (com a senha, se pedirem; um que não abrir não impede os outros); a prévia mostra a parte das taxas de cada operação e o lançamento que a recebe (ambíguos, a pessoa escolhe; sem nada no dia exato, vale um lançamento até 5 dias antes ou depois, confirmado pela pessoa quando a nota não traz o código). Sem lançamento, o caminho completo é importar antes o Excel da B3, mas a linha também pode virar compra ou venda pela própria nota (ADR 0028): "Lançar pela nota", com o código sugerido (o da nota, o que a pessoa já deu àquele nome ou o do Cadastro) ou digitado; o código fica lembrado para as próximas notas, e o Excel que vier depois não repete o negócio. Aplicar grava as taxas (entram no preço médio e no ganho) e passa a data de liquidação para a do pregão; o IRRF da nota é imposto adiantado e não entra no custo: quando o líquido da nota mostra que saiu, a parte de cada venda vale na apuração do mês no lugar da estimativa, e a tela Imposto diz de onde veio. O PDF e a senha não são guardados, aplicar de novo substitui e "Desfazer" volta o que ninguém mudou depois (inclusive apaga as compras e vendas que a nota criou). Linha com outra quantidade ou preço que um lançamento perto: "Ligar a um lançamento" leva as taxas e, marcando "Usar a quantidade e o preço da nota", corrige o lançamento (desfazer volta o de antes). Direito ou recibo de subscrição na nota fica de fora (a carteira ainda não guarda essa posição): a nota entra sem ele e aparece em "Pendências das notas".
- **Renda fixa e outros e reserva:** CDB, Tesouro, fundos, cripto e saldo em conta são acompanhados pelo valor (`/holdings`: aporte, resgate, saldo informado, encerramento); o rendimento sai dos saldos. Os marcados como reserva de emergência ficam fora do patrimônio, das metas e do plano e aparecem em `/reserve`, com meta em meses de custo de vida e o aviso de quanto da reserva só vence depois de hoje (não dá para sacar já). A reserva em meses de gasto real usa uma só base em toda tela (Visão geral, patrimônio líquido e `/reserva`): gasto médio dos meses fechados com movimento, em reais, sem "Para terceiros" (item 15). O rendimento é comparado ao CDI do Banco Central nos mesmos dias, de um saldo informado ao seguinte ([ADR 0005](adr/0005-cdi-do-banco-central.md)); investimento sem saldo há mais de 35 dias gera aviso para atualizar. Plano: [plans/2026-11-18-holdings-reserve-movimentacao.md](plans/2026-11-18-holdings-reserve-movimentacao.md).
- **Projeção na curva e Tesouro (ADR 0020):** no cadastro em reais, um indexador opcional (prefixado, % do CDI, IPCA + taxa) dá o valor na curva hoje e no vencimento, como estimativa bruta, antes do IR (CDI publicado nos dias passados e média recente adiante; IPCA de 12 meses), no detalhe e na Agenda. Com o título do Tesouro e a quantidade, e as cotações ligadas, o valor de hoje vem do PU de resgate do arquivo público do Tesouro Transparente. Com a tributação do cadastro (tabela regressiva, isento até 2026 ou 5% a partir de 2027, Lei 15.588/2026; no Tesouro, sempre a tabela regressiva), aparece também o líquido estimado hoje e no vencimento: IOF e IR de um resgate total, cada aplicação pelo seu prazo (ADR 0027, caso rf-001).
- **Patrimônio líquido em reais** (página **Patrimônio**, `/patrimonio`): investimentos + reserva + contas − cartões; o que está em dólar entra pela PTAX de venda mais recente do Banco Central (`GET /market/ptax`, ADR 0016), com a data e a taxa na tela. Só para acompanhar; sem cotação, o dólar fica fora com aviso.
- **Simulador** (Análise): o rendimento e a inflação de partida vêm do CDI recente e do IPCA de 12 meses do Banco Central (`GET /market/premises`, nada da pessoa sai), para a conta sair em valores de hoje; sem eles, a tela avisa que 10% e 0% são exemplos.
- **Análise e lista de acompanhamento:** a tela `/analise` é dividida em abas (Desempenho, Oportunidades em `/analise/oportunidades`, Risco em `/analise/risco` e Simulador em `/analise/simulador`). Mostra a evolução do valor de mercado × aplicado (`GET /portfolio/value-history`), recalculada do ledger com fechamentos **públicos** guardados num cache global sem `user_id`; nenhum valor da pessoa é gravado ([ADR 0006](adr/0006-historico-de-valor-por-cotacoes-publicas.md)). Também traz cotação × preço médio × preço teto, a recomendação de compra pelas metas e rankings. A lista de acompanhamento (`/watchlist`) guarda ativos para comprar depois, com preço teto e nota, e entra nas oportunidades. Plano: [plans/2026-11-19-portfolio-analysis.md](plans/2026-11-19-portfolio-analysis.md).
- **Tela inicial:** na primeira entrada (Visão geral ainda vazia) e em Conta, a pessoa escolhe onde o app abre: Visão geral, Finanças, Patrimônio ou Agenda. Vale ao abrir uma aba ou entrar na conta; depois, o menu funciona normalmente, e um link direto é respeitado. Fica só neste navegador, por pessoa.
- **Primeiros passos da carteira:** na Visão geral, um cartão com quatro passos (trazer da B3, conferir as posições, definir uma meta, ligar as cotações), o próximo com a dica e o atalho; "Já conferi" marca o segundo, as cotações se ligam no próprio cartão (só os códigos saem) e "Não mostrar mais" o esconde neste navegador. Some quando tudo estiver feito.
- **Brasil e exterior** (Posições): quanto da carteira está em reais e em dólar (PTAX mais recente, reserva fora) e a meta no exterior da carteira em uso (`GET`/`PUT /allocation/region`). A falta ou a sobra usa o total de hoje. É uma referência: o plano de aporte continua por moeda e por classe.
- **Rentabilidade, composição e simulador** (ADR 0015, plano 2026-11-30): em Análise, a rentabilidade ponderada no tempo da **Bolsa** (ou da **Bolsa + renda fixa**, que soma os investimentos acompanhados pelo valor, fora a reserva) contra CDI, IPCA, Ibovespa, dólar e S&P 500, à escolha (`GET /portfolio/returns`, com as cotações ligadas; quem tem dólar vê a carteira inteira em reais, com a parte em dólar pela PTAX de venda de cada dia, ou só os reais, ADR 0019), o mapa de blocos da concentração, a cascata de onde veio o ganho e o simulador de meta com aportes mensais (contas na web, em centavos). A tabela **Ano a ano contra os índices** mostra cada ano da carteira ao lado de CDI, IPCA, Ibovespa, dólar e S&P 500, com a diferença em pontos percentuais.
- **Fechamento do mês** (`/fechamento`): o mês num lugar só, a partir de `/portfolio/history`, `/income` e `/finance/summary`; imprimir ou salvar em PDF pelo navegador.
- **LGPD:** cada pessoa exporta tudo o que é dela em JSON (`GET /account/export`) e pode apagar a conta, com senha e a palavra `APAGAR`; o `ON DELETE CASCADE` leva sessões, importações, lançamentos, eventos, proventos, investimentos por valor, reserva, classes, metas, preço teto, metas por ativo, lista de acompanhamento e auditoria. Também pode sair dos outros dispositivos. Plano: [plans/2026-11-16-lgpd-account.md](plans/2026-11-16-lgpd-account.md). Entram também as carteiras e os DARFs pagos.
- Cotações: só com opt-in do usuário, enviando apenas os tickers ([ADR 0003](adr/0003-provedor-de-cotacoes.md)). Os indicadores do mercado da visão geral (`GET /market/indicators`: dólar, euro, Ibovespa, S&P 500, Dow Jones, Nasdaq, Brent, ouro e bitcoin) seguem o mesmo opt-in e enviam só símbolos fixos do servidor, nada da pessoa.
- **Cotação parada:** posição cuja última cotação tem mais de 7 dias (ativo deslistado, código trocado ou fonte fora) ganha um aviso na Visão geral, ao lado do de saldos desatualizados.
- Prioridade dos conectores e formato por corretora: [ADR 0002](adr/0002-conectores-por-corretora.md).
- Regras: `.claude/rules/pipelines.md`. Diagrama de sequência: [architecture/overview.md](architecture/overview.md).

## 4. Fiscal

```mermaid
flowchart LR
  LED[(ledger)] --> PM[preço médio com custos]
  PM --> VEN[vendas do mês por categoria]
  VEN --> ISE{isenção aplicável?}
  ISE -->|sim| ISEN[rendimento isento]
  ISE -->|não| RES[resultado − prejuízo acumulado]
  RES --> IR[IR devido − IRRF]
  IR --> DARF{≥ mínimo?}
  DARF -->|sim| GUIA[demonstrativo DARF]
  DARF -->|não| ACU[acumula para o mês seguinte]
  LED --> POS31[posição em 31/12 a custo] --> BD[IRPF: Bens e Direitos]
  ISEN & GUIA --> REN[IRPF: rendimentos e renda variável]
  LED --> USD[negócios e proventos em dólar] --> PTX[PTAX de cada data] --> EXT[exterior: 15% no ano]
```

- Cada regra tem vigência e fonte legal (`domain/tax/rules.py`, validadas em 20/11/2026; ADR 0007). O IR é **recalculado** do ledger a cada consulta (`GET /tax/monthly`, `GET /tax/irpf`); só o prejuízo de antes do primeiro lançamento é guardado. Dúvidas abertas e o que o app faz com cada uma: [fiscal/duvidas.md](fiscal/duvidas.md).
- Venda com a data de liquidação do extrato marca o mês como estimativa; importar o Excel de Negociação traz o pregão e tira a marca. Vencimento do DARF pelo mês do pregão e com fechamentos bancários: nunca depois do real.
- Tela `/imposto`: aba **Mensal** (termômetro dos R$ 20 mil, DARF a vencer e vencidos, prejuízo a compensar, meses) e aba **Declaração** (Bens e Direitos como ficha por ativo: tabela comparativa, campos na ordem do programa com CNPJ e razão social do Cadastro, proventos do ano por código e histórico de 31/12 por ano; para declarar conferindo o valor, com renda fixa e Tesouro pelo valor aplicado em 31/12 dos dois anos, caso irpf-007, e o JCP a receber em 31/12 como lembrete sem código, dúvida 30; rendimentos por código, renda variável do ano).
- **E se eu vender?** (botão em Posições): `POST /tax/simulate-sale` apura o mês sem e com uma venda de hoje, na memória, e mostra resultado, imposto a mais, quanto sobra e o novo peso. Nada é gravado. Fora da carteira principal e no exterior, só o resultado e o motivo.
- **DARF pago:** cada mês mostra a situação (a pagar, vencido sem pagamento, pago, pago a menor). A pessoa marca o DARF como pago com a data e os valores da guia (principal, multa e juros: o app não calcula atraso). Um selo no menu e um cartão na Visão geral avisam quando há DARF a pagar ou vencido.
- **Exterior** (aba **Exterior (anual)**, `GET /tax/foreign`, Lei 14.754/2023):
  - ações, ETFs e REITs em dólar da carteira principal, cada venda e provento em dólar e em reais;
  - custo pela PTAX de venda do dia da compra e venda pela do dia da venda;
  - perda levada aos anos seguintes uma vez; 15% no ajuste anual;
  - o imposto retido lá fora (informado no provento em dólar) convertido pela PTAX de compra e abatido até o que o provento acrescenta. Caso exterior-001.
  - **Bens e Direitos do exterior:** cada ativo com o grupo 03, código 01, o país, a situação em 31/12 dos dois anos em reais (cada compra pela PTAX de venda do dia dela) com o dólar ao lado e a discriminação para copiar; ETF e REIT com aviso de conferir o código. A aba IRPF aponta para cá. Caso exterior-002.
- Casos documentados em `docs/fiscal/casos/`, cada um com teste `@pytest.mark.fiscal`; o agente `tax-validator` revisa.

### Várias carteiras (ADR 0009)

- Cada pessoa tem até 10 carteiras; a **principal** é a do imposto de renda e da reserva, e as outras servem para acompanhar e simular.
- O seletor no topo troca a carteira em uso. A escolha fica no navegador e vai em todo pedido no header `X-Carteira-Portfolio`; o servidor só aceita uma carteira da própria pessoa.
- Lançamentos, importações, proventos, eventos, renda fixa, metas e preço teto são por carteira. Classe do ativo, lista de acompanhamento, meta da reserva e prejuízo inicial do IR são da pessoa.
- `/imposto` e `/reserva` usam sempre a principal. Tornar outra carteira principal (tela **Carteiras**, com confirmação) move o imposto para ela; nada é apagado.

### Visão da família (ADR 0018)

- Na tela **Família**, a pessoa escolhe uma carteira, informa o e-mail de outra conta do app e confirma a senha (e o código, com 2FA). Pode permitir ou não cotações.
- Quem recebe abre em **Compartilhadas com você** e vê posições, renda fixa e outros e proventos, sem alterar nada. Os totais de Finanças só com a permissão própria (abaixo).
- A leitura passa só por `GET /shared/{id}`; as rotas normais continuam respondendo 404 para carteira de outra pessoa.
- Cada abertura aparece na atividade de quem compartilhou. O acesso sai quando essa pessoa tira, quando quem vê sai, ou quando a carteira ou uma das contas é apagada.
- **Investimentos da família** (ADR 0021): com alguma carteira compartilhada com ela, a pessoa clica em **Somar** e vê o total em reais (dólar pela PTAX), por pessoa e por classe: as carteiras dela mais as compartilhadas. Só leitura, por `GET /family/overview`; cada carteira alheia somada aparece na atividade do dono, e um acesso tirado sai da soma na hora.
- **Finanças (ADR 0026):** ao dar o acesso, uma caixa à parte (desligada) deixa a pessoa ver os totais do mês: saldo de contas e cartões, o que entrou e saiu e o total por categoria. Lançamentos e descrições nunca aparecem. Para mudar depois, tirar o acesso e dar de novo.

## 5. Segurança

```mermaid
flowchart TD
  A[Claude: deny de segredos e comandos destrutivos] --> B[pre-commit: gitleaks, ruff S, chave privada, pip-audit]
  B --> C[PR: gitleaks, pip-audit, pnpm audit, semgrep, Trivy]
  C --> D[Semanal: OWASP ZAP baseline]
  D --> E[Revisões: /security-check, security-auditor, /security-review]
  E --> F[Runtime: authz por usuário, Argon2id+TOTP, AES-GCM, redação de PII]
```

- **Login com verificação em duas etapas** (opcional por pessoa, ADR 0008): senha certa → desafio de 5 min em cookie HttpOnly → código do aplicativo (ou de recuperação) → sessão. Até 5 tentativas por desafio e 10 códigos errados por hora (30 por dia) por pessoa; cada erro aparece na atividade da conta. Com o 2FA ligado, sair dos outros dispositivos e apagar a conta pedem também o código.
- **Login com passkey** (ADR 0022): em Conta, a pessoa confirma a senha (e o código, com 2FA) e cadastra uma passkey no aparelho (digital, rosto ou PIN). Na entrada, **Entrar com passkey** pede um desafio de uso único (5 min, cookie HttpOnly), o aparelho assina e a sessão abre sem senha e sem código do 2FA (a verificação do usuário já é obrigatória). A senha continua valendo. Trocar ou redefinir a senha apaga as passkeys. Domínio e origens vêm de `WEBAUTHN_RP_ID` e `WEBAUTHN_ORIGINS` (https fora de `localhost`).
- **Convite para a família:** fora do computador local o cadastro é fechado. Quem administra o servidor roda `python -m carteira.admin invite --base-url <endereço>` e entrega o link `<endereço>/#convite=...` à pessoa; ele vale uma conta e 7 dias. Ao abrir o link, a tela já vem no "Criar conta"; o token fica depois do `#` (não vai ao servidor até o cadastro) e é apagado da barra de endereço. Se o cadastro falhar (e-mail já em uso, senha fraca), o convite continua valendo. Runbook: [convite-familia](runbooks/family-invite.md).
- **Trocar e redefinir a senha** (ADR 0010): em Conta e privacidade, a troca pede a senha atual (e o código, com 2FA), encerra os outros aparelhos e troca o cookie deste. Quem esqueceu pede a quem administra o servidor, que roda `python -m carteira.admin reset-link <e-mail>` e entrega o link (uso único, 30 min, token depois do `#`); a página `/redefinir-senha` grava a senha nova, encerra todas as sessões e mantém o 2FA. Passo a passo em `docs/runbooks/password-reset.md`.
- **Limpeza periódica:** sessões, desafios do 2FA e das passkeys e links de redefinição vencidos, convites vencidos ou usados há mais de 30 dias e a auditoria com mais de `AUDIT_RETENTION_DAYS` dias (padrão 730, decisão D3), são apagados por uma tarefa da própria API a cada `AUTH_CLEANUP_INTERVAL_MINUTES` (padrão 60; 0 desliga) e por `python -m carteira.admin cleanup`.
- **Repositório público** (desde 06/12/2026): secret scanning e push protection do GitHub, gitleaks no PR e no push, `main` protegida contra force push e exclusão, `.gitignore` que barra PDFs, planilhas, exportações e dumps; nunca commitar dado real.
- **Limites de uso:** alterações por IP e por sessão por minuto (429), `statement_timeout` de 15 s em toda consulta ("a operação demorou demais"), limitadores próprios para login, cadastro e reautenticação.
- **Cifra campo a campo:** segredo TOTP com a chave de dados da pessoa (AES-256-GCM, embrulhada pela `APP_MASTER_KEY`); códigos de recuperação só como HMAC.
- Achado **crítico/alto bloqueia o merge**.
- Toda mudança de superfície de ataque atualiza o [threat model](security/threat-model.md), que também guarda o histórico das revisões.
- Detalhes em [security/README.md](security/README.md).

## 6. Documentação

```mermaid
flowchart LR
  M[Mudança em arquivo] --> RD[README da pasta]
  M --> DD{tipo de mudança}
  DD -->|decisão| ADR[docs/adr]
  DD -->|tabela/coluna| DATA[docs/architecture/modelo-de-dados.md]
  DD -->|regra fiscal| FIS[docs/fiscal]
  DD -->|superfície de ataque| SEC[docs/security]
  DD -->|processo/ferramenta| FLX[docs/fluxos.md]
  RD & ADR & DATA & FIS & SEC & FLX --> CK[scripts/check_docs.py no pre-commit e no CI]
```

- **Regra:** a documentação é atualizada no mesmo commit da mudança.
- `check_docs.py` garante que cada pasta tem README citando todos os seus arquivos e subpastas. O conteúdo é conferido no review (`code-reviewer`).
- Exceções: `.github/SOBRE.md` (o GitHub usaria `.github/README.md` como página do repositório) e `.claude/README.md` único (README dentro de `rules/`, `commands/` ou `agents/` seria carregado como regra, comando ou agente).

## Concentração, viver de renda, fechamento e contador

- **Onde está o dinheiro** (Análise): contas e investimentos em reais somados por instituição, com a parte de cada uma (cartões, dívidas e dólar ficam de fora).
- **Quedas da bolsa** (Análise, aba Risco): pela série da Rentabilidade, quanto a bolsa está abaixo do pico agora, a maior queda com as datas e o tempo até voltar ao pico, e o pior período de 12 meses seguidos; só com as cotações ligadas.
- **Concentração** (Análise): a pessoa escolhe o máximo por ativo e por classe; o que passa aparece no cartão e em "Para fazer" na visão geral. Só posições da moeda. Os limites ficam na conta (`/allocation/limits`, uma linha por pessoa); o plano de aporte avisa quando uma classe passaria do limite. Três perfis preenchem os dois limites como ponto de partida (ativo/classe): conservador 5%/70%, moderado 10%/50% e arrojado 20%/60%. São escolha do projeto, não regra de mercado nem recomendação; só os limites são guardados, não o perfil. O cartão também avisa quando a meta de uma classe é maior que o limite.
- **Ritmo real:** o aporte por mês do simulador já vem com o dinheiro novo médio dos últimos 12 meses (da série de valor, sem cotações; menos de um ano conta desde o começo), e a meta de patrimônio diz "no ritmo atual, chega em MM/AAAA" pelo crescimento médio do patrimônio em 12 meses (sem crescimento ou além de 50 anos, diz isso).
- **Simulador:** além de juntar um valor, "viver de renda" calcula o patrimônio cujo rendimento do mês paga a renda desejada sem consumir o principal. A inflação informada sai da rentabilidade ((1+r)/(1+i)−1) e os valores ficam em reais de hoje.
- **Fechamento do mês:** passa a mostrar o imposto do mês (DARF e situação) e as etapas das metas.
- **De onde veio o resultado** (Análise, depois da evolução, com as cotações): ganho de cada ativo no ano ou desde o começo (fim − início − dinheiro novo + proventos, pela mesma base da evolução), somado por classe, e os ativos que mais puxaram para cima e para baixo (`GET /portfolio/contributions`).
- **Como a carteira mudou** (Análise, com as cotações): a carteira em 31/12, um ano atrás ou outra data ao lado da de hoje: valor e parte de cada classe e quem entrou, saiu ou mudou de quantidade (`GET /portfolio/snapshot?day=`). Posições do ledger vezes o fechamento da data; sem preço, o custo, com aviso.
- **Resumo da semana** (`/resumo`, aba do Fechamento do mês, com atalho na Visão geral): ganho por ativo e proventos dos últimos 7 dias (`GET /portfolio/contributions?since=`), os próximos 7 dias da Agenda, oportunidades, lançamentos a conferir e o que está pendente.
- **Ano a ano** (Análise, abaixo do gráfico de evolução, com as cotações): uma linha por ano com início + dinheiro novo + resultado (preço + vendas) = fim, os proventos e o ganho do ano; segue o filtro de moeda e de classe.
- **Relatório anual** (`/relatorio-anual`, aba do Fechamento do mês): o ano da bolsa em reais numa página para guardar: valor a mercado no início e no fim com a ponte início + dinheiro novo + resultado (preço + vendas) = fim, o ganho do ano com os proventos, rentabilidade contra o CDI (com as cotações), compras e vendas, proventos por ativo e o DARF do ano; imprimir ou salvar em PDF. No fim, a **retrospectiva do dinheiro do dia a dia** (Finanças, da pessoa e não da carteira; AUVP): quanto entrou, saiu e sobrou no ano (com o ano anterior ao lado, em ano encerrado), a taxa de poupança, o mês mais caro, o mais leve, os meses no azul, o gasto médio, o gráfico de 12 meses e as 5 maiores categorias de gasto. Só em reais, sem transferências nem "Para terceiros"; em ano em curso vai até hoje e o mês em curso fica fora dos destaques. Carrega à parte: se Finanças falhar, a bolsa continua.
- **Fechamento do mês (2026-12-12):** mostra também a rentabilidade e o ganho da bolsa no mês (com o CDI; só com as cotações ligadas), o patrimônio no fim do mês e o % dos gastos sem categoria, com atalho para categorizar; nos 10 primeiros dias, a Visão geral lembra de abrir o fechamento do mês passado.
- **Pacote para o contador** (Imposto, declaração anual): um HTML montado no navegador com o ano apurado (inclui os pendentes de conferência com o valor de 31/12: aplicado, a receber ou custo); não sai nada do computador.

## Vencimentos da renda fixa

Cada investimento acompanhado pelo valor pode ter **vencimento** e **taxa combinada** (texto como "110% do CDI"; o app não projeta o valor com ela). Com data e valor, o investimento entra na Agenda e no arquivo de calendário; passado o vencimento sem encerrar, aparece como pendente.

## Objetivos com nome e prazo

Em **Objetivos** (aba da página Patrimônio) a pessoa cria alvos como viagem ou entrada do imóvel: valor, mês-alvo opcional e o que já guardou, ou o saldo de uma conta de Finanças ligada. A tela mostra quanto falta e quanto guardar por mês. São da pessoa (não da carteira), até 30, e entram na exportação.

## Aluguel de ações

Em **Aluguel de ações** a pessoa envia as notas de empréstimo em PDF (com a senha, se houver). Cada contrato liquidado vira um registro da carteira em uso (`POST /imports/lending-notes`); a mesma nota não entra duas vezes e o PDF não é guardado. A tela mostra o que segue emprestado (quantidade atual da última nota de cada contrato), o rendimento por ativo nos últimos 12 meses e por ano; os prazos dos contratos abertos entram na Agenda. Uma nota enviada por engano pode ser apagada inteira. **Não mexe na posição** (as ações emprestadas continuam contando) nem nos proventos. Desde 21/12/2026, o Imposto de renda anual mostra o líquido da remuneração de quem emprestou, pelo ano da liquidação, na ficha de tributação exclusiva/definitiva, sem código sugerido (imposto retido na fonte e definitivo; caso aluguel-001). O reembolso de proventos pago pelo tomador ainda não entra (dúvida 23).

## Patrimônio mês a mês

A página Patrimônio (carteira principal) mostra o total em reais no fim de cada um dos últimos 12 meses: ações e fundos **pelo custo** (sem cotação), investimentos por valor, contas (saldo inicial mais lançamentos) e dívidas de cartão, em que toda compra importada conta, mesmo a anterior ao saldo inicial (`GET /net-worth/history`). Exterior fica de fora. Conta ou investimento cadastrado depois entra só a partir da data dele, e a tela avisa que o salto vem do cadastro, não de rendimento. Nada é gravado: tudo é derivado dos lançamentos.

## Etiquetas e conferência dos lançamentos

Cada lançamento aceita até 5 **etiquetas** curtas e a marca **conferido** (com o banco). A lista filtra os não conferidos e busca também por etiqueta; abaixo, a soma do ano por etiqueta, sem transferências. O app não classifica despesa dedutível: a etiqueta só junta o que a pessoa marcou. As marcas sobrevivem à edição do lançamento e saem se a importação for desfeita.

## Aviso de backup atrasado

Com `BACKUP_DIR` configurado, a Visão geral avisa quando o último backup passou de 7 dias ou não há nenhum na pasta (`GET /account/backup-status`: só a data, pelo nome do arquivo; nunca o caminho). O app não roda o backup sozinho. Com `BACKUP_COPY_DIR` (D4, opcional), o `admin backup` copia o mesmo arquivo cifrado para essa pasta fora do repositório, com a mesma retenção (runbook `backup-restore.md`). A chave mestra é trocada com `admin rotate-master-key` (runbook `key-rotation.md`).

# Preço teto, resultado com proventos e balanceamento por ativo

> **Para agentes:** execute com `superpowers:executing-plans` (TDD, commits pequenos).

**Status:** em implementação na branch `feat/position-metrics-rebalance`, empilhada sobre `feat/cdi-benchmark` (PR #27).

**Pedido:**

- Um lugar para cadastrar e atualizar o **preço teto** de cada ativo.
- Para cada posição: preço de hoje e variação, **valor aplicado**, **valor de mercado** e resultado, em R$ e %.
- **Resultado com proventos** (valorização + proventos recebidos).
- **Indicação de balanceamento** por tipo de investimento e por ativo.

## Decisões (padrões, reversíveis)

1. **Preço teto** é cadastrado pela pessoa, por ativo e na moeda do ativo. Distância até ele = (teto − preço) ÷ teto × 100: positivo = abaixo do teto. Precisa de cotação (opt-in, ADR 0003).
   - Sugestão opcional pelo **método Bazin**: proventos por ação dos últimos 12 meses ÷ 6%.
   - Os proventos por ação vêm de cada provento ÷ a quantidade informada nele (sem quantidade, a quantidade atual).
   - É uma sugestão para a pessoa aceitar, nunca gravada sozinha.
2. **Resultado com proventos** = valor de mercado − valor aplicado + proventos recebidos do ativo (todo o histórico), e o % sobre o valor aplicado. Sem cotação, mostra só os proventos (o "com proventos" precisa do valor de mercado).
3. **Meta por ativo** é a % dentro da classe, por moeda. As metas de uma classe somam 100% e valem só para ativos daquela classe; vazio apaga.
   - **Indicação:** a % atual do ativo na classe contra a meta e a diferença em R$ até a meta (sobre o valor atual da classe).
   - **Na classe:** a diferença em R$ até a meta da classe.
4. **Plano de aporte em dois níveis:**
   - **Classes:** como hoje (só compra, proporcional ao que falta).
   - **Ativos:** o valor da classe é dividido pelos ativos com meta, também pelo que falta.
   - **Preço teto:** ativos acima do teto (com cotação) ficam de fora, e o valor vai para os outros.
   - **Quantidade sugerida:** valor ÷ cotação, arredondada para baixo, em reais (no exterior, com fração, mostra só o valor).
   - **Classe sem metas por ativo:** o plano para na classe e explica.
5. **Tabela nova `user_asset_settings`** (usuário + ativo): preço teto e meta na classe. Exportação LGPD v4.

## Depois da revisão

- **Proventos:** só os já pagos até hoje contam como recebidos. O Bazin usa a janela móvel de 12 meses até hoje e soma as linhas do mesmo pagamento (uma por corretora) antes de dividir.
- **Metas que não somam 100%** (um ativo mudou de classe): valem na proporção da soma, na tela e no plano, com aviso na classe.
- **Plano com cotações:**
  - só os tickers da moeda do aporte saem do computador;
  - ativo com preço teto e sem cotação fica de fora e é listado.
- **Órfãos:** desfazer importação e excluir lançamento ou evento apagam teto e metas de ativos que saíram do histórico.
- **Limitação:** a sobra abaixo de uma cota inteira não é redistribuída entre os ativos.

## Tarefas

1. **Domínio** (TDD):
   - `rebalance.plan_contribution` genérico (qualquer chave);
   - `split_by_weights` com ativos elegíveis;
   - `portfolio/metrics.py`: resultado com proventos, distância até o teto, proventos por ação e teto Bazin.
2. **Dados:** migração 0005 (`user_asset_settings`) e `AssetSettingsRepository`, sempre por `user_id`.
3. **Aplicação e API:**
   - `PUT /assets/{ticker}/ceiling`;
   - `PUT /allocation/tickers` (metas por ativo de uma classe);
   - `/portfolio` com os números novos por posição e por moeda;
   - plano com os ativos;
   - exportação v4;
   - testes de isolamento.
4. **Web:**
   - Posições com duas visões ("Resultado" e "Balanceamento") e "Ajustar" por ativo (preço teto com a sugestão Bazin);
   - metas por ativo em cada classe;
   - plano de aporte por ativo;
   - "com proventos" na visão geral.
5. **Documentação, revisão e QA.**

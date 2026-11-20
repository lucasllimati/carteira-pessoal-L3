# Redesenho: layout mais largo, visão geral densa, cotações do mercado e Posições numa tabela só

> **Para agentes:** execute com `superpowers:executing-plans` (TDD, commits pequenos).

**Status:** em implementação na branch `feat/ui-redesign`, empilhada sobre `feat/portfolio-analysis` (PR #33).

## O que o dono pediu (2026-11-19, com prints)

- **Espaço:** "muito espaço em branco"; simplificar ao máximo e melhorar a proporção e a barra lateral.
- **Visão geral:** mais dados e gráficos, com um panorama geral e alguns detalhes.
- **Cotações do mercado:** dólar, euro, petróleo, Ibovespa, Dow Jones e outros, para ter noção do dia.
- **Posições:** simplificar numa tabela só, com filtro, porque Ações, FIIs e os outros têm os mesmos campos.
- **Renda fixa:** o cartão "Rendimento informado" somava a reserva, que fica fora do patrimônio.
- **Assessor:** um agente que analise a carteira com frequência.

## Decisões (minhas, reversíveis)

1. **Moldura:**
   - O conteúdo fica encostado na barra lateral, com largura máxima de 1600 px e grades que crescem em telas largas. Antes era centralizado em 1152 px.
   - Barra lateral mais estreita (14 rem), em grupos: Carteira (Visão geral, Posições, Análise, Proventos), Pelo valor (Renda fixa e outros, Reserva), Dados (Lançamentos, Importar) e Em breve.
2. **Visão geral em painel de 12 colunas:**
   - patrimônio com cartões de resumo;
   - evolução de valor de mercado × aplicado (a mesma série da Análise, 12 meses);
   - onde está o dinheiro;
   - mercado hoje (indicadores);
   - maiores altas e baixas da carteira no dia;
   - proventos;
   - oportunidades (top 5) e recomendação de compra (top 5), com atalho para a Análise;
   - avisos (saldo desatualizado, custo a informar, metas).
3. **Indicadores do mercado:** `GET /market/indicators`.
   - **Lista fixa no servidor:** dólar, euro, Ibovespa, S&P 500, Dow Jones, Nasdaq, petróleo Brent, ouro e bitcoin. Nenhum dado da pessoa sai do computador.
   - **Login e header anti-CSRF sempre:** contato com terceiro. O opt-in das cotações vale na web (a faixa só busca com as cotações ligadas); na API não há `?quotes=true` porque nada da pessoa vai ao provedor.
   - **Sem conexão de banco presa:** o login fecha a transação antes da chamada ao Yahoo.
   - **Valores** como string decimal com unidade.
4. **Posições numa tabela só:**
   - filtro por classe em chips (Todas, Ações, FIIs…) e por moeda, e busca por código;
   - ordenação por coluna, com comparação exata de decimais;
   - as visões Resultado e Balanceamento continuam;
   - as metas por ativo ficam num botão quando há uma classe filtrada.
5. **Renda fixa:** o rendimento do cartão do patrimônio exclui a reserva, que mostra o próprio rendimento.
6. **Erros de validação da API** (lista do Pydantic) viram mensagem em português, em vez de "erro 422".
7. **Assessor:** agente local do Claude Code (`.claude/agents/assessor-carteira.md`) e comando `/assessor`.
   - Analisa o resumo da carteira que a pessoa baixa na tela Análise (arquivo local).
   - Notícias só dos códigos da carteira, com pedido explícito: códigos e dados vão ao modelo e à busca.
   - Relatório com o mesmo aviso de que não é recomendação de consultor registrado na CVM.

## Tarefas

1. **API:** indicadores do mercado (porta, adaptador Yahoo com lista fixa, rota, testes, threat model).
2. **Web, moldura e visão geral:** tokens de layout, barra lateral, painel e cotações do mercado.
3. **Web, Posições:** tabela única, filtros, ordenação e testes da lógica de filtro e ordem.
4. **Web, correções:** cartão da renda fixa e mensagem de erro da API.
5. **Assessor:** agente, comando, botão "Baixar resumo" na Análise e documentação.
6. **QA e revisão:** Playwright + axe (claro, escuro, 360 px e telas largas), `code-reviewer`, `security-auditor` e PR.

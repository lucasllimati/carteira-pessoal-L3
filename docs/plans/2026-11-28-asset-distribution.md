# Distribuição da carteira e cadastro dos ativos

## Pedido

"Quero gráfico de distribuição geral (gráfico de pizza) por valor investido, gráfico por gestora, podendo editar no cadastro, por ramo, segmento, tipo, ativo, nacional/internacional."

Decisões do dono em 28/11/2026:

- **Fonte:** "B3 sugere, eu ajusto". Num clique, o app busca o setor e o segmento nas páginas públicas da B3, enviando só o código de 4 letras; a pessoa edita tudo no cadastro. É uma extensão da exceção do ADR 0011 e fica registrada no ADR 0012.
- **Ordem da rodada:** gráficos e cadastro (este PR), depois editar lançamentos e proventos vindos de arquivo, depois Finanças F1, F2 e F3.

## O que a B3 entrega (conferido em 28/11/2026)

- **Empresas e units:**
  - `GetListedSupplementCompany` (a mesma rota dos proventos) traz o `codeCVM`;
  - `GetDetail` com o `codeCVM` traz `industryClassification` no formato "Setor / Subsetor / Segmento", por exemplo "Financeiro / Holdings Diversificadas / Holdings Diversificadas".
- **FIIs:** nem a lista nem o detalhe dos fundos respondem pelas rotas públicas (lista vazia; o detalhe exige um CNPJ que a B3 não informa). A gestora e o segmento dos FIIs ficam **manuais**.

## Desenho

### Dados

- **Tabela `user_asset_profiles`, por pessoa** (como a classe escolhida):
  - colunas `ticker`, `sector`, `segment`, `manager` (gestora) e `region` (`nacional`, `internacional` ou nulo = automático);
  - único por `(user_id, ticker)`;
  - migração 0016; exportação LGPD v12; apagar a conta apaga.
- **Nacional × internacional automático:**
  - pela moeda: dólar é internacional;
  - pela classe: BDR, stock, ETF do exterior e REIT são internacionais;
  - o resto é nacional;
  - a pessoa pode trocar, por exemplo um ETF em reais de índice estrangeiro, como o IVVB11.

### API

- `GET /assets/profiles`: para cada ativo do ledger da carteira em uso:
  - classe e moeda;
  - setor, segmento e gestora salvos;
  - região efetiva e se ela é automática.
- `PUT /assets/{ticker}/profile`: salva os campos.
  - Texto aparado, espaços repetidos viram um, sem caracteres de controle.
  - Limites: 60 caracteres para setor e segmento, 80 para gestora.
  - Vazio = nulo.
- `DELETE /assets/{ticker}/profile`: apaga o cadastro do ativo.
- `POST /assets/profiles/suggest` (anti-CSRF, uma por pessoa de cada vez):
  - preenche **só o setor e o segmento vazios** das ações e units da carteira, pela B3;
  - devolve quantos preencheu, quantos já tinham e os códigos que falharam;
  - roda em três fases como a busca de proventos: a conexão com o banco não fica presa durante a chamada.
- **Adaptador `b3_profile.py`:**
  - mesmas proteções do `b3_income.py`, com o HTTP compartilhado num módulo próprio;
  - cache por código de 24 horas (o setor quase nunca muda);
  - `codeCVM` só com dígitos;
  - "Setor / Subsetor / Segmento" validado (três partes, tamanho e caracteres).

### Web (Análise → "Distribuição da carteira")

- **Rosca** (pedido explícito do dono) com até 7 partes; com 8 ou mais, as 6 maiores e o resto em "Outros" (que lista quem junta). % com uma casa, arredondada. Ao lado, uma lista ordenada com cor, nome, valor e %: é onde se compara com precisão.
  - Cores categóricas fixas na ordem, validadas pela skill dataviz nos fundos claro e escuro.
  - O aviso de contraste abaixo de 3:1 é coberto pela lista com os nomes.
  - 2 px de espaço entre as fatias.
- **Dimensões:** classe (tipo), ativo, setor (ramo), segmento, gestora, nacional × internacional.
- **Valor investido:**
  - custo das posições abertas;
  - saldo informado dos investimentos por valor (renda fixa, Tesouro, fundos, cripto, conta), como no patrimônio da visão geral.
  - Os investimentos por valor entram como "Renda fixa e outros" em setor, segmento e gestora.
- **Por moeda** (a chave R$/US$): sem PTAX, real e dólar não se somam.
- "Sem setor", "Sem segmento" e "Sem gestora" aparecem como fatias, para mostrar o que falta cadastrar.
- **Cadastro:** botão "Editar cadastro" abre a tabela dos ativos (setor, segmento, gestora, região) com "Salvar" por linha, e "Sugerir pela B3" preenche o que estiver vazio.
- O modo "ocultar valores" esconde os valores, e as % continuam.
- **Atual × meta (23/12/2026):** "Comparar com a meta" troca a rosca e a lista por duas roscas (hoje e meta) e uma tabela com o valor, a meta e a diferença; por tipo usa as metas das classes e, por ativo de uma classe, as metas dos ativos. Só metas definidas pela pessoa; investimentos por valor da classe ficam de fora da comparação por ativo (não têm meta por ativo).

## Verificação

- TDD no domínio (região automática, limpeza dos textos) e no leitor da B3 (respostas sintéticas).
- Rotas com teste de isolamento entre pessoas e carteiras.
- Vitest do agrupamento (6 fatias mais "Outros", somas exatas).
- Playwright com axe nos temas.
- Revisões `code-reviewer` e `security-auditor` (conector novo).

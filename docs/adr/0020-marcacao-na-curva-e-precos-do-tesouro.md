# 0020. Marcação na curva da renda fixa e preços do Tesouro Transparente

- **Status:** Aceito (o líquido estimado veio no ADR 0027)
- **Data:** 2026-12-08
- **Decisores:** dono do projeto (itens "marcação na curva" e "cotações do Tesouro" do roadmap)

## Contexto

- Os investimentos por valor (ADR 0004) guardam vencimento e a taxa combinada só como texto
  (`rate_label`). O valor atual é o último saldo informado; a pessoa não via quanto a
  aplicação deve valer no vencimento, nem quanto vale hoje "na curva".
- O app já guarda o CDI diário (`index_rates`, ADR 0005) e busca o IPCA mensal em memória
  (ADR 0015).
- Para títulos do Tesouro Direto existe uma fonte pública oficial: o CSV
  `PrecoTaxaTesouroDireto.csv` do Tesouro Transparente (CKAN), com taxas e preços unitários
  de compra e de venda (resgate) de todos os títulos, desde 2002 (~15 MB).
- O IR da renda fixa (tabela regressiva, IOF) ainda não tem regra fiscal documentada no
  projeto.

## Decisão

- **Indexador estruturado e opcional** em `holdings` (`index_kind` + `index_rate`):
  prefixado (% a.a., acima de 0 até 100), % do CDI (acima de 0 até 300) ou IPCA + % a.a.
  (0 a 30) ou Selic + % a.a. (0 a 10, desde 2026-12-24), até 4 casas. Só em reais. `rate_label` continua texto livre.
- **Projeção bruta, antes do IR** (`domain/fixed_income.py`): 252 dias úteis por ano
  (feriados nacionais e dias sem expediente bancário, aproximação do calendário ANBIMA);
  cada fluxo (o último saldo informado e os aportes e resgates depois dele) é levado à data
  a partir do próprio dia. Valores na curva hoje e no vencimento (se ainda por vir).
  - **CDI:** nos dias passados, o CDI publicado guardado; no resto, a premissa = média das
    taxas diárias dos últimos 30 dias anualizada. % do CDI incide sobre a taxa do dia.
  - **IPCA:** premissa = IPCA acumulado dos 12 últimos meses publicados (sem os 12 meses,
    sem projeção); `(1 + IPCA)(1 + taxa)` ao ano. Desde 2026-12-24, nos meses passados vale
    o IPCA publicado de cada mês, repartido pelos dias úteis (aproximação: o Tesouro corrige
    do dia 15 ao dia 15); a série é pedida sempre desde 2000, igual para todos.
  - **Selic + taxa** (Tesouro Selic): a Selic diária publicada (série 11 do SGS, guardada
    em `index_rates` com série própria) nos dias passados e a média recente anualizada no
    resto; `(1 + Selic do dia)(1 + taxa)^(1/252)`. A série própria evita supor Selic = CDI.
  - As premissas voltam na resposta e aparecem na tela. Toda projeção é rotulada
    "Estimativa bruta, antes do IR". **Nenhum IR de renda fixa é calculado.**
- **Real × projetado** (2026-12-24, pedido do dono): no detalhe, uma segunda conta parte da
  **aplicação**, e não do último saldo, e fica ao lado de cada saldo informado e do preço de
  resgate do Tesouro. Só compara: patrimônio, reserva e metas seguem pelo saldo informado.
  Sem vencimento, a curva anda 12 meses. Título com juros semestrais fica acima do real, e a
  tela avisa. Desde 2026-12-25, com título ligado e o opt-in, entra também a linha do preço
  de resgate no **fim de cada mês** (do mesmo download, em memória: nenhuma tabela nem pedido
  novo). Ela começa na última compra ou resgate, porque a quantidade informada é a de hoje.
- **Tesouro Transparente como provedor de mercado** (`adapters/market_data/tesouro_transparente.py`):
  - o arquivo público é baixado inteiro (o pedido é igual para qualquer pessoa: nada dela
    sai), só com o **opt-in de cotações** (`?quotes=true`) e só se houver título ligado;
  - cache até o dia seguinte por processo; falha espera 10 minutos sem apagar o bom; uma
    atualização por vez, sem fila; prazo total de 60 s, corpo até 40 MB, linha até 512
    bytes, até 400 mil linhas; cabeçalho, datas e números validados, arquivo estranho é
    recusado inteiro.
- **Título ligado ao investimento** (`treasury_bond` + `treasury_quantity`, com o
  vencimento em `maturity_date`): com o opt-in, o valor de hoje = PU de venda (resgate) do
  dia mais recente publicado × quantidade, em centavos (HALF_EVEN). É mostrado no detalhe;
  o patrimônio, a reserva e as metas continuam pelo último saldo informado.

## Alternativas consideradas

| Alternativa                                             | Por que não                                                                                                   |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Calcular o líquido (IR regressivo e IOF)                | Regra fiscal sem fonte documentada no projeto; fica para quando houver (regra do CLAUDE.md).                  |
| Premissa do CDI pela meta Selic ou pelo Focus           | Outra fonte externa; a média recente do CDI guardado já existe e é transparente.                              |
| JSON do site do Tesouro Direto                          | Rota não documentada, protegida contra robôs e instável; o CSV do Tesouro Transparente é dado aberto oficial. |
| Guardar os preços do Tesouro no banco                   | Só o preço do dia importa; cache em memória por dia basta e não cria tabela global nova.                      |
| Trocar o valor atual (patrimônio) pelo preço do Tesouro | Misturaria um dado que depende do opt-in no patrimônio e nas metas; fica como informação no detalhe.          |

## Consequências

- **Positivas:** a pessoa vê quanto cada aplicação deve valer no vencimento e na Agenda;
  título do Tesouro com valor de mercado sem digitar saldo; nenhum dado da pessoa sai.
- **Negativas / custos:**
  - estimativa depende de premissa (CDI recente, IPCA de 12 meses) e de saldo informado;
  - calendário de dias úteis aproximado; títulos com juros semestrais projetados como se
    não pagassem cupom (o preço do Tesouro já reflete isso no valor de hoje);
  - o primeiro pedido do dia com o opt-in espera o download (~15 MB) até 60 s.
  - a lista de investimentos também completa o CDI guardado no Banco Central (como a
    comparação com o CDI, sem o opt-in de cotações; desligável com `BENCHMARKS_ENABLED=false`).
- **Revisar quando:** houver regra fiscal da renda fixa documentada; o Tesouro mudar o
  formato do arquivo; a pessoa pedir que o preço do Tesouro entre no patrimônio.
- **Cota dos fundos (2026-12-27):** a mesma regra do Tesouro vale para o informe diário da CVM: o valor pela cota aparece ao lado do saldo, e só vira saldo quando a pessoa confirma.

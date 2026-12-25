# Faixa de preço na tela Oportunidades

Pedido do dono (2026-12-23), na tela Oportunidades (preço × preço médio e teto): mostrar o
preço teto e a média de preço, ou a faixa das últimas semanas, por exemplo "a média dos
últimos 30, 60, 90 e 120 dias foi X e oscilou de Y até Z". O dono pediu para achar a melhor
forma; as escolhas abaixo são minhas, como proposta.

## Como ficou

- **Um seletor de período para a lista toda** (30, 60, 90 ou 120 dias; 90 de partida), em vez
  de quatro números por ativo: a lista continua curta e comparável. Os quatro períodos de um
  ativo ficam num detalhe fechado ("Ver os quatro períodos").
- **Por ativo**, abaixo da barra contra o preço médio: a linha "PM R$ … · Teto R$ …", uma
  **trilha** com a faixa da mínima à máxima do período, a média (traço), a cotação de hoje
  (círculo), o PM (losango) e o teto (haste com cabeça quadrada), a frase "Últimos 90 dias: média R$ X, de R$ Y
  a R$ Z." e "Cotação de hoje N% abaixo da média dos últimos 90 dias.". Uma legenda única no
  topo explica as formas (nunca só cor).
- **Dados:** `GET /portfolio/price-ranges?currency=&quotes=true` (domínio
  `domain/portfolio/price_range.py`, caso de uso `application/price_ranges.py`). Os
  ativos são as posições abertas da moeda mais a lista de acompanhamento; os fechamentos
  vêm do cache global de preços públicos (o mesmo do histórico de valor, ADR 0006), e só os
  códigos saem para o provedor. Sem `quotes=true` (opt-in de cotações) a lista vem vazia e
  nem o cache é tocado.
- **A faixa chega à parte:** a lista aparece com as cotações e a faixa entra quando a API
  responde; se falhar, a lista segue e o card mostra a mensagem com "Tentar de novo".
- **Ocultar valores** esconde todos os reais (média, extremos, PM, teto); a posição relativa
  na trilha e as % continuam.

## Regras da janela

- A janela é os últimos N dias corridos antes de hoje (hoje fora, porque a cotação de hoje
  já está na linha); média dos fechamentos arredondada em centavos (meio para o par);
  mínima e máxima são fechamentos, com a data (empate: o dia mais recente).
- A API **recusa** a janela (em vez de chutar) quando: não há fechamento (`no_data`); o
  histórico conhecido começa mais de 7 dias depois do início da janela (`short_history`);
  há menos de 70% dos pregões esperados na janela (`few_sessions`, desde 2026-12-25);
  ou dois fechamentos seguidos pulam 30% ou mais (`possible_split`).

## Limites conhecidos

- O cache guarda o preço **da época**, sem ajuste de desdobramento ou grupamento. Por isso o
  salto de 30% ou mais recusa a janela; uma bonificação pequena (abaixo de 30%) não é
  detectada e pode distorcer a faixa.
- São **fechamentos**, não mínima e máxima do pregão (intraday).
- No máximo 100 ativos por pedido (o que o provedor atende por chamada; acima disso, 422 antes
  de chamar o provedor, em vez de deixar os últimos em ordem alfabética sem fechamento em
  silêncio). Uma busca por pessoa de cada vez e uma fila própria da rota
  (`get_price_ranges_gate`, 429 e 503 repetidos pela tela com `whenFree`), separada da
  evolução para as duas abas não disputarem a mesma vaga.
- A média é arredondada em centavos: ativo abaixo de R$ 0,01 não é o caso desta carteira.
- **Cache parado:** só vale o que o cache cobre até 3 dias antes de hoje (a regra de
  `close_on`). Se o provedor falhou, o ativo sai da lista em vez de mostrar uma "média dos
  últimos 90 dias" feita de fechamentos de semanas atrás ou deixados por outra pessoa. Ativo
  suspenso ou deslistado há mais de 3 dias também sai: não é oportunidade.

## Verificação

- Domínio com TDD e Hypothesis (série calma: mínima ≤ média ≤ máxima); caso de uso com
  fakes; rota com teste de isolamento, login, cabeçalho do app, teto, fila e ativo sem
  dado.
- Vitest das contas da tela (`lib/price-range.ts`) e da marcação do card (carregando, erro,
  janela recusada, valores ocultos).
- Playwright em 1366 e 390 px com axe.
- `security-auditor` (rota nova que lê o cache e fala com o provedor) e `code-reviewer`.

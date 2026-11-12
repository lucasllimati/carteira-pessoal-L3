---
paths:
  - "apps/api/src/carteira/adapters/connectors/**"
  - "apps/api/src/carteira/adapters/market_data/**"
  - "apps/api/src/carteira/application/imports/**"
  - "apps/api/src/carteira/application/jobs/**"
---

# Importações, conectores e jobs

## Camadas
- **raw**: arquivo/resposta original, cifrado, com hash SHA-256, `import_id` e retenção de 90 dias.
- **parsed**: linhas normalizadas e validadas (Pydantic), ainda sem efeito na carteira.
- **ledger**: lançamentos canônicos (`transactions`, `income_events`, `cash_entries`). Posições, preço médio e IR são **derivados** do ledger, nunca editados à mão.

## Idempotência
- Reimportar o mesmo arquivo/período = mesmo resultado (zero duplicatas). Teste obrigatório.
- `dedupe_key` = hash determinístico dos campos naturais (data, ativo, tipo, quantidade, valor, ref. da fonte), por `user_id`.
- Arquivo com hash já importado: responder "já importado" sem reprocessar (a menos que `force=True`).
- Gravação em lote dentro de uma transação; falha = rollback total + `import` marcado `failed` com motivo.

## Reprocessamento
- Recalcular derivados (posições, PM, IR do mês) a partir de uma data: `recompute(user_id, since=date)`.
- Lançamento retroativo dispara recálculo a partir da data dele, nunca do zero.
- Eventos corporativos (desdobramento, grupamento, bonificação, amortização) entram no ledger e disparam recálculo.

## Conectores
- Cada fonte implementa a porta `Connector` / `MarketDataProvider`; trocável sem mexer no domínio.
- Conector desligável por config e por usuário; desligado por padrão se envia dados a terceiros (Pluggy).
- HTTP: timeout explícito, retry com backoff só em erros transitórios, `User-Agent` genérico, sem PII na URL.
- Respeitar rate limit e termos de uso; scraping de sites de terceiros é proibido.
- Cache de cotações/índices por (fonte, ticker, data); dado histórico fechado não é rebuscado.

## Qualidade de dados
- Validar no parse: datas plausíveis, quantidade > 0 em compra/venda, moeda conhecida, ticker no cadastro (ou criar pendente).
- Linhas inválidas vão para `import_errors` com motivo; não abortam o lote inteiro, salvo erro estrutural do arquivo.
- Após importar: conciliação de totais (soma do arquivo == soma gravada) registrada no `import`.
- Particionar/indexar séries de cotação por `(asset_id, date)`; consultas sempre com intervalo de datas.

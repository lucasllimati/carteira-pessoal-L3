---
paths:
  - "apps/api/src/carteira/adapters/connectors/**"
  - "apps/api/src/carteira/adapters/market_data/**"
  - "apps/api/src/carteira/application/imports.py"
  - "apps/api/src/carteira/application/brokerage_notes.py"
  - "apps/api/src/carteira/application/lending.py"
  - "apps/api/src/carteira/application/finance/imports.py"
  - "apps/api/src/carteira/application/maintenance.py"
---

# Importações, conectores e tarefas

## Camadas
- **upload**: o arquivo é lido em memória e **nunca guardado**; ficam só o nome (dígitos mascarados) e o SHA-256 em `imports`/`finance_imports`. PDFs são lidos num processo separado, sem segredos (ADR 0017).
- **parsed**: o conector devolve um `ParseResult` (linhas válidas + `ParseError` por linha), sem efeito na carteira.
- **ledger**: lançamentos canônicos (`trades`, `corporate_events`, `income_events`, `holding_entries`, `finance_transactions`). Posição, preço médio, IR e patrimônio são **derivados** do ledger a cada leitura, nunca editados à mão nem guardados.

## Idempotência
- Reimportar o mesmo arquivo/período = mesmo resultado (zero duplicatas). Teste obrigatório.
- `dedupe_key` = hash determinístico dos campos naturais (data, ativo, tipo, quantidade, valor, ref. da fonte), único por carteira (ou por conta, em Finanças).
- Arquivo com hash já importado: responder "já importado" sem reprocessar.
- Gravação na transação da requisição, sob a trava da pessoa; falha = rollback total. Desfazer a importação apaga o que ela trouxe.
- Linha que o usuário corrigiu fica no lugar (mesma chave); a excluída vai para `import_exclusions` e não volta ao reimportar.

## Revalidação
- Toda escrita no ledger (importar, desfazer, lançar, editar, evento, nota) revalida só os ativos tocados (`application/revalidate.py`): uma leitura e um `build_portfolio`.
- O que não fecha com o ledger salvo (venda sem posição, day trade) é recusado com linha e motivo; o resto entra (ADR 0004).
- Eventos corporativos (desdobramento, grupamento, bonificação, subscrição) entram no ledger como `CorporateEvent`.

## Conectores
- Cada fonte de mercado implementa uma porta de `domain/market.py` (`QuoteProvider`, `PriceHistoryProvider`, `MarketIndicatorProvider`, `UsdRateProvider`); trocável sem mexer no domínio.
- Envio a terceiros só com opt-in e só com os códigos dos ativos (nunca quantidade ou valor). Pluggy e LLM: desligados por padrão.
- HTTP: host fixo, prazo total explícito, resposta com tamanho máximo, sem cookies, proxy nem redirecionamento, `User-Agent` genérico, sem PII na URL; falha vira "sem dado", nunca 500.
- Respeitar rate limit e termos de uso; raspar site de terceiro só com exceção registrada em ADR (B3: ADR 0011 e 0012).
- Cache de cotações e índices por (fonte, código, data); fechamento público fica em `price_history` sem `user_id` (ADR 0006).

## Qualidade de dados
- Validar no parse: datas plausíveis, quantidade > 0 em compra/venda, moeda conhecida, código normalizado (`normalize_ticker`).
- Linha inválida vira erro com número da linha e motivo em pt-BR; não aborta o arquivo, salvo erro estrutural.
- Arquivo hostil (zip bomb, XML com DTD, células gigantes) vira erro genérico, sem repetir o conteúdo.
- Consultas de séries sempre com intervalo de datas e pelo índice.

# carteira.adapters.market_data: provedores de mercado

Implementações da porta `QuoteProvider` (`domain/market.py`). Escolha e motivos no [ADR 0003](../../../../../../docs/adr/0003-provedor-de-cotacoes.md).

| Arquivo | Para que serve |
|---|---|
| `yahoo.py` | `YahooQuoteProvider`: cotação pelo endpoint público de gráficos do Yahoo Finance, sem chave. Posição em BRL → símbolo `TICKER.SA`; em USD → `TICKER`. Devolve preço, variação do dia (%) e horário da cotação. |

## Comportamento

- **Opt-in:** só é chamado quando o usuário marca "Buscar cotações atuais" (`?quotes=true`). Sai da máquina **apenas o código do ativo**.
- **Falha silenciosa por ativo:** erro HTTP, timeout, JSON inválido ou aninhado demais, `NaN`/`Infinity`, preço fora de (0, 10^9), horário fora da faixa plausível, moeda diferente da posição ou resposta grande demais → o ativo fica sem cotação ("indisponível" na tela). A porta nunca lança.
- **Limites:** até 100 tickers por envio (o restante fica sem cotação); prazo total de 8 s por envio (o que não chegou é ignorado); host fixo; ticker validado (`[A-Z0-9][A-Z0-9.-]{0,11}`) antes de entrar na URL; resposta lida em stream e cortada em 1 MB (também pelo `Content-Length`); sem redirecionamentos; até 6 requisições em paralelo num executor compartilhado.
- **Privacidade:** cookies do provedor nunca são guardados nem devolvidos; proxy/`.netrc` do ambiente ignorados (`trust_env=False`); User-Agent genérico.
- **Cache:** em memória por (ticker, moeda): 60 s para sucesso e 60 s para falha (não repete chamadas que falharam), no máximo 2048 entradas (LRU).
- **Atenção:** endpoint não oficial; pode mudar ou limitar acesso. Alternativa prevista: brapi (exige `BRAPI_TOKEN`).

# carteira.adapters.market_data: provedores de mercado

Implementações da porta `QuoteProvider` (`domain/market.py`). Escolha e motivos no [ADR 0003](../../../../../../docs/adr/0003-provedor-de-cotacoes.md).

| Arquivo | Para que serve |
|---|---|
| `yahoo.py` | `YahooQuoteProvider`: cotação pelo endpoint público de gráficos do Yahoo Finance, sem chave. Posição em BRL → símbolo `TICKER.SA`; em USD → `TICKER`. Devolve preço, variação do dia (%, com 4 casas; fora de −100% a 10.000%, fica sem variação) e horário da cotação. |
| `bcb.py` | `BcbCdiProvider`: CDI diário (série 12 do SGS do Banco Central, % ao dia) para a comparação da renda fixa e da reserva (ADR 0005). Só o código da série e o intervalo de datas saem; blocos de até 5 anos; resposta até 512 KB, validada (data dd/mm/aaaa dentro do intervalo pedido, taxa entre 0 e 1% ao dia, sem NaN); qualquer falha vira "sem dado"; o mesmo intervalo não é pedido de novo antes de 6 horas. |

## Comportamento

- **Opt-in:** só é chamado quando o usuário marca "Buscar cotações atuais" (`?quotes=true`). Sai da máquina **apenas o código do ativo**.
- **Falha silenciosa por ativo:** erro HTTP, timeout, JSON inválido ou aninhado demais, `NaN`/`Infinity`, preço fora de [10^-8, 10^9) (guardado com 8 casas), horário fora da faixa plausível, moeda diferente da posição ou resposta grande demais → o ativo fica sem cotação ("indisponível" na tela). A porta nunca lança.
- **Limites:** até 100 tickers por envio (o restante fica sem cotação); prazo total de 8 s por envio (o que não chegou é ignorado); host fixo; ticker validado (`[A-Z0-9][A-Z0-9.-]{0,11}`) antes de entrar na URL; resposta lida em stream e cortada em 1 MB (também pelo `Content-Length`); sem redirecionamentos; até 6 requisições em paralelo num executor compartilhado.
- **Privacidade:** cookies do provedor nunca são guardados nem devolvidos; proxy/`.netrc` do ambiente ignorados (`trust_env=False`); User-Agent genérico.
- **Cache:** em memória por (ticker, moeda): 60 s para sucesso e 60 s para falha (não repete chamadas que falharam), no máximo 2048 entradas (LRU).
- **Atenção:** endpoint não oficial; pode mudar ou limitar acesso. Alternativa prevista: brapi (exige `BRAPI_TOKEN`).

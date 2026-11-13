# carteira.adapters.market_data: provedores de mercado

Implementações da porta `QuoteProvider` (`domain/market.py`). Escolha e motivos no [ADR 0003](../../../../../../docs/adr/0003-provedor-de-cotacoes.md).

| Arquivo | Para que serve |
|---|---|
| `yahoo.py` | `YahooQuoteProvider`: cotação pelo endpoint público de gráficos do Yahoo Finance, sem chave. Posição em BRL → símbolo `TICKER.SA`; em USD → `TICKER`. Devolve preço, variação do dia (%) e horário da cotação. |

## Comportamento

- **Opt-in:** só é chamado quando o usuário marca "Buscar cotações atuais" (`?quotes=true`). Sai da máquina **apenas o código do ativo**.
- **Falha silenciosa por ativo:** erro HTTP, timeout, JSON inválido, moeda diferente da posição ou resposta grande demais → o ativo fica sem cotação ("indisponível" na tela), sem derrubar a requisição.
- **Limites:** host fixo; ticker validado (`[A-Z0-9][A-Z0-9.-]{0,11}`) antes de entrar na URL; timeout de 5 s; resposta até 1 MB; sem seguir redirecionamentos; até 6 requisições em paralelo.
- **Cache:** 60 s em memória por (ticker, moeda), compartilhado no processo da API.
- **Atenção:** endpoint não oficial; pode mudar ou limitar acesso. Alternativa prevista: brapi (exige `BRAPI_TOKEN`).

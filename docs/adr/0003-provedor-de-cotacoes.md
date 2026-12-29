# 0003. Provedor de cotações e opt-in de envio de tickers

- **Status:** Aceito
- **Data:** 2026-11-13
- **Decisores:** Lucas Lima

## Contexto

A tela da carteira precisa de cotação atual para mostrar valor de mercado e rentabilidade. O ADR 0001 previu brapi (B3) e Yahoo/yfinance (exterior). Ao testar: o brapi passou a exigir token até para cotação simples (`MISSING_TOKEN`); o endpoint público de gráficos do Yahoo responde sem chave para B3 (`ITSA4.SA`) e EUA (`VOO`). Buscar cotação envia os códigos dos ativos a um terceiro, o que revela a composição da carteira (não quantidades nem valores).

## Decisão

- Porta `QuoteProvider` no domínio; implementação padrão `YahooQuoteProvider` (endpoint `v8/finance/chart`), sem chave.
- Buscar cotações é **opt-in** por envio (caixa na tela, lembrada só no navegador); sem opt-in, nenhum dado sai da máquina.
- Só o ticker é enviado. Falha de cotação nunca derruba a tela: o ativo aparece como "indisponível".
- Limites por envio: até 100 tickers e prazo total de 8 s; resposta lida em stream até 1 MB; 6 requisições em paralelo; cache de 60 s para sucesso e para falha.
- Resposta do terceiro validada (números finitos e plausíveis, horário em faixa) antes de entrar no cálculo; cookies do provedor descartados. Em 2026-12-16 o nome público do ativo, que já vinha na mesma resposta, passou a aparecer ao lado do código: nenhum dado a mais sai, e o texto é limpo e limitado a 60 caracteres (`domain/asset_name.py`).
- Enquanto não há login, o opt-in vem do cliente; a rota exige header próprio contra CSRF. Com a família, o opt-in passa a ser por usuário no servidor.

## Alternativas consideradas

| Alternativa                           | Por que não                                                                                    |
| ------------------------------------- | ---------------------------------------------------------------------------------------------- |
| brapi como padrão                     | Exige token para qualquer ticker; fica como alternativa quando houver `BRAPI_TOKEN`            |
| Biblioteca `yfinance`                 | Dependência maior, faz scraping de páginas e muda com frequência; o endpoint de gráficos basta |
| Buscar sempre, sem opt-in             | Contraria a regra de dados a terceiros só com consentimento                                    |
| Scraping de Investidor10/StatusInvest | Viola termos de uso (ADR 0001)                                                                 |

## Consequências

- **Positivas:** valor de mercado e rentabilidade sem cadastro nem custo; provedor trocável.
- **Negativas / custos:** endpoint não oficial pode mudar, limitar ou bloquear; cotações podem ter atraso; tickers revelados ao Yahoo quando o usuário opta.
- **Revisar quando:** o endpoint falhar com frequência, houver token do brapi, ou a carteira for compartilhada com família (opt-in por usuário no servidor).

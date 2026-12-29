# 0056. Conta em dólar com saldo, sem prender compra a conversão

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

Quem investe fora manda reais, paga IOF, taxa e um câmbio pior que o oficial. O app só conhecia a PTAX, então o custo de levar o dinheiro não aparecia em lugar nenhum.

## Decisão

1. **A conversão é um lançamento próprio** da carteira (`dollar_conversions`, migração 0108), com os valores do comprovante. IOF e taxa são digitados: as alíquotas mudam, e o app não as adivinha.
2. **As conversões enchem um saldo.** Compras gastam dele; vendas e proventos voltam para ele. O saldo é calculado na leitura, nunca gravado.
3. **O custo é a diferença para a PTAX de venda do dia:** IOF, taxa e o resto, que é o câmbio da corretora.
4. **O resultado em reais se divide** em ativo, dólar e custos, e a soma sempre fecha. Se o saldo ficou negativo em algum dia, faltam conversões: a tela diz quanto, e não mostra resultado.
5. **O imposto não muda.** Ele segue pela PTAX do dia de cada compra (caso exterior-001); a tela só mostra a estimativa que já existia, e só na carteira principal.

## Alternativas

| Alternativa                         | Por que não                                                                   |
| ----------------------------------- | ----------------------------------------------------------------------------- |
| Prender cada compra a uma conversão | Uma remessa vira cinco compras, e um dividendo reinvestido não tem conversão. |
| Conta em dólar em Finanças          | Misturaria o saldo da corretora com o banco do dia a dia.                     |

## Consequências

- Exportação v85.
- O provento estimado entra no saldo, porque o dinheiro caiu mesmo; no imposto ele continua fora até ser confirmado.
- Investimento em dólar acompanhado pelo valor fica fora do saldo, e a tela avisa.

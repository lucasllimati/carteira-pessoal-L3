# 0063. Taxas do Tesouro e preço teto com prêmio sobre o IPCA+

- **Status:** aceito
- **Data:** 2027-01-01
- **Decisores:** dono do projeto, a partir das telas de referência que trouxe.

## Contexto

O preço teto sugerido usa o método Bazin: proventos de 12 meses divididos por 6%. Com o Tesouro IPCA+ pagando mais de 7% acima da inflação, 6% aceita receber menos de um ativo de risco do que de um título público. O arquivo do Tesouro, que o app já baixa (ADR 0020), traz a taxa de compra de cada título, e ela era descartada.

## Decisão

1. **Aba Tesouro** em Renda fixa (`GET /market/treasury-rates`): a taxa de hoje de cada título com preço de compra no último dia publicado, a do fim do mês passado, a de um ano antes e o gráfico de três anos.
2. **Prêmio sobre o Tesouro** no preço teto: a taxa do IPCA+ sem juros semestrais mais perto de 10 anos, mais os pontos que a pessoa escolher (o campo começa em 2). O botão preenche o retorno desejado; o teto continua sendo o que ela salvar.
3. **Bazin continua** como ponto de partida, com 6%.

## Alternativas

| Alternativa | Por que não |
| --- | --- |
| Trocar o 6% pelo Tesouro para todos | Mudaria a sugestão de quem já decidiu pelo método original. |
| Modelo de Gordon (crescimento dos proventos) | O resultado muda demais com um crescimento que ninguém conhece. |
| Comparar com o prefixado ou o CDI | São taxas com a inflação dentro; o provento de fundo e de ação costuma acompanhar a inflação, então o par certo é o IPCA+. |

## Consequências

- **Positivas:** o teto passa a conversar com o que o título público paga hoje.
- **Negativas:** o prêmio é opinião; a tela diz o que ele significa, mas não qual é o certo.
- **Revisar quando:** o Tesouro mudar o arquivo.

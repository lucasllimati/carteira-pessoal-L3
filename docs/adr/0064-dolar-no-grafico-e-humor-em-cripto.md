# 0064. Dólar no gráfico, mapa do dia e medo e ganância em cripto

- **Status:** aceito
- **Data:** 2027-01-01
- **Decisores:** dono do projeto, a partir das telas de referência que trouxe.

## Contexto

As referências mostram três coisas que o app não tinha: o gráfico do dólar com médias e linhas de preço, um mapa com a variação do dia de cada ativo e o índice de medo e ganância em cripto. A tela Gráfico (ADR 0062) só abria ativo da pessoa.

## Decisão

1. **Dólar em reais** na tela Gráfico, sempre disponível (`BRL=X`, que o app já pede como referência), com as mesmas médias, IFR e alertas. Fica fora da carteira e da lista de acompanhamento. Qualquer outro código continua exigindo ser da pessoa.
2. **Mapa do dia:** o mapa da composição, em Análise, ganha a opção "Variação de hoje". Só os ativos da pessoa, com a cotação que já veio; nenhum pedido novo. O sinal vem escrito no bloco e a cor só reforça, até 3%.
3. **Medo e ganância:** `GET /market/crypto-mood`, da API pública da alternative.me, mostrado só no gráfico de uma cripto da pessoa. Pedido fixo, no máximo um por hora, só com o opt-in de cotações e com `BENCHMARKS_ENABLED`. A fonte aparece ao lado do número, como ela pede.

## Alternativas

| Alternativa | Por que não |
| --- | --- |
| Mapa de todo o Ibovespa ou do S&P 500 | Exigiria o preço e o tamanho de centenas de empresas a cada visita, sem dizer nada da carteira. |
| Embutir o gráfico do TradingView | Código de terceiro na página e a lista de ativos da pessoa exposta a ele (ADR 0062). |
| Ler páginas do Fundamentus | Não há API; os dados de fundos já vêm da CVM. |
| Índice de medo e ganância para a bolsa | Não há um público e aberto para o Brasil. |

## Consequências

- **Positivas:** dólar, dia e humor do mercado sem sair do app.
- **Negativas:** mais uma fonte externa. Se ela falhar, o quadro avisa e o resto da tela segue.
- **Revisar quando:** a fonte mudar a API ou as condições de uso.

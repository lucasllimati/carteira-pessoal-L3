# 0061. Inflação dos preços: por grupo, no bolso da pessoa e numa cesta fixa

- **Status:** aceito
- **Data:** 2027-01-01
- **Decisores:** dono do projeto, que pediu um jeito mais confiável e real de acompanhar a inflação.

## Contexto

O app usa o IPCA cheio, que é a média de uma família do país. "Sua inflação", em Finanças, compara o **gasto** de dois anos: comprar mais também aumenta, e são precisos 24 meses de extrato. Nenhum dos dois diz quanto subiu o preço do que a pessoa compra.

O IBGE publica todo mês, na tabela 7060 da API de agregados, a variação e o peso de cada grupo do IPCA. Os produtos pesquisados são fixos por anos; o que muda de família para família é o peso.

## Decisão

1. **Por grupo:** a variação de 12 meses e do mês dos nove grupos, com o peso oficial. Uma consulta fixa por dia ao IBGE, igual para todo mundo; nada da pessoa sai. Segue a chave `BENCHMARKS_ENABLED`.
2. **No seu bolso:** a mesma variação oficial com o peso dos gastos da pessoa nos 12 meses até o mês do índice. Basta um mês com gasto, e a tela diz quantos entraram. O grupo vem do nome da categoria; sem grupo claro (Compras, Impostos, Seguros), vale o índice geral.
3. **Sua cesta:** a pessoa escolhe produtos, diz quanto compra por mês e anota o preço (`basket_prices`, migração 0118). O índice é **encadeado**: cada mês compara só os produtos que já tinham preço no mês anterior, então um produto novo não mexe no passado. Sem anotação no mês, repete o último preço.
4. **Tela própria**, `/inflacao`, aba de Patrimônio. A de Finanças continua, porque responde outra pergunta.

## Alternativas

| Alternativa | Por que não |
| --- | --- |
| IGP-M ou IPC-Fipe como "inflação real" | O primeiro é quase todo atacado e dólar; o segundo é só a cidade de São Paulo. |
| Ler o preço nos extratos | O extrato traz o total da compra, não o preço de cada produto. |
| Buscar preço em sites de mercado | Muda de loja, marca e tamanho, e diria a terceiros o que a pessoa compra. |
| A pessoa escolher o grupo de cada categoria | Mais uma configuração; o nome acerta as padrão. Fica para quando fizer falta. |

## Consequências

- **Positivas:** um número de preço, e não de gasto, desde o primeiro mês de uso.
- **Negativas:** dentro do grupo, a variação é a média do IBGE, não a da loja da pessoa; é para isso que serve a cesta, que depende de anotar todo mês.
- **Revisar quando:** o IBGE trocar a tabela (a estrutura atual vale desde 2020).

# ADR 0036: "Tudo" em reais como padrão, com a moeda como filtro opcional

- **Status:** Aceito
- **Data:** 2026-12-26
- **Decisores:** dono do projeto, que pediu "por padrão mostra tudo (tanto dólar quanto real)" em 2026-12-26.

## Contexto

Cada tela abria em reais e escondia o que está em dólar atrás de um botão. Quem investe nas duas moedas via só uma parte da carteira e precisava somar de cabeça.

## Decisão

- **"Tudo" é o padrão** em todas as telas com as duas moedas; "Reais" e "Dólares" viram filtro. Com uma moeda só, o filtro não aparece.
- **Totais e gráficos somam em reais** pela PTAX mais recente (ADR 0016), a mesma para todas as datas. Assim o último ponto do gráfico é igual ao total da tela, e a variação do câmbio não aparece como ganho do ativo.
- **A Rentabilidade é a exceção:** continua com a PTAX de cada dia (ADR 0019), porque ali o câmbio faz parte do retorno.
- **A cotação usada e a data ficam sempre na tela**, embaixo do filtro.
- **Cada ativo, venda e provento da lista segue na moeda dele.** Só os totais convertem. A visão compartilhada da Família, que é só leitura, converte também as linhas.
- **As metas continuam por moeda:** 100% dos reais e 100% dos dólares. Não se somam; em "Tudo", as duas aparecem lado a lado.
- **Sem a cotação do dólar, "Tudo" não é oferecido** e a tela diz por quê. Nada é somado com cotação inventada.
- A conta é feita na web (`lib/in-reais.ts`), em centavos exatos, com os números que a API já entrega por moeda. O imposto não usa nada disto.

## Alternativas

- **Converter cada dia pela PTAX do dia em todos os gráficos:** o câmbio apareceria como ganho do ativo, e o total não bateria com a soma das posições.
- **Mostrar dois totais lado a lado:** é o que o filtro já fazia; não responde "quanto eu tenho".

## Consequências

- Em "Tudo", o histórico em dólar é uma leitura aos valores de hoje, não quanto valia em reais na época.
- Nos proventos, "meses com provento" some no grupo que recebeu nas duas moedas, porque um mês poderia contar duas vezes.

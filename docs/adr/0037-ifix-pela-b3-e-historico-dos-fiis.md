# ADR 0037: IFIX pelas estatísticas da B3 e histórico do valor patrimonial dos FIIs

- **Status:** Aceito
- **Data:** 2026-12-26
- **Decisores:** dono do projeto, que pediu em 2026-12-26 P/VP, valor patrimonial com histórico, Selic e IFIX para comparar.

## Contexto

O P/VP e o valor patrimonial de hoje já vinham da CVM (ADR 0012), sem histórico. O IFIX esperava uma fonte (pendência M8): o Yahoo tem a cotação do dia, mas não a série.

## Decisão

- **IFIX:** página pública de estatísticas de índices da B3, no mesmo site e com as mesmas proteções do ADR 0011. Só o nome do índice e o ano saem do computador, e só com as cotações ligadas. Os dias entram no cache de fechamentos de sempre.
- **Selic:** a série diária do Banco Central que a renda fixa já usa (ADR 0020).
- **Valor patrimonial mês a mês:** os informes mensais da CVM dos últimos cinco anos fechados e do atual, baixados inteiros.
- **P/VP do mês:** último fechamento do mês ÷ valor patrimonial do mesmo mês, os dois na cota da época.
- **Desdobramento:** quando a cota muda por um número inteiro e o patrimônio do fundo quase não muda, os meses anteriores são divididos por esse número (o HGBS11, em 2025, dividiu por 10). Sem isso o gráfico mostraria uma queda que não houve.

## Consequências

- Se a B3 mudar a página, o IFIX some da comparação e o resto continua.
- O P/VP é informação, nunca recomendação de compra: um fundo pode estar barato por um bom motivo.

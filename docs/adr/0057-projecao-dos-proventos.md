# 0057. Projeção dos proventos: normal, pessimista e eventual

- **Status:** aceito
- **Data:** 2026-12-29

## Contexto

"O que vem pela frente" e o "Histórico mês a mês" repetiam o último ano num número só, da carteira inteira. Não dava para saber quais ativos entravam, com quantas cotas, nem se um pagamento único do ano passado inflava a conta. Um anúncio menor do que a projeção não a corrigia, e nunca se conferia se ela acertava.

## Decisão

1. **Uma regra só, por ativo e mês, por cota:** líquido, em cotas de hoje, a partir do que a pessoa recebeu. As duas telas leem a mesma resposta (`outlook`, `this_month` e `checked` em `GET /income`).
2. **Normal:** o mesmo mês do último ano. Quem paga todo mês (3 de cada 4 meses do último ano, e ao menos 3) e não tem aquele mês repete a mediana dos últimos 12 meses.
3. **Pessimista:** o menor valor mensal dos últimos 36 meses, nos meses em que o ativo costuma pagar. Nunca acima da normal.
4. **Eventual, fora das somas:** o mês que só pagou no último ano, tendo tido a chance antes (o mês vizinho conta), e o que passa do dobro do costume.
5. **O certo substitui a projeção**, para mais ou para menos: lançado, estimado ou anunciado. Abaixo da metade do projetado ele é tratado como parte (um JCP antes do dividendo), e a projeção fica. No mês em curso, o que já caiu conta como certo.
6. **Conferência:** para cada um dos 12 meses fechados, a projeção é refeita só com o que se sabia na véspera e com as cotas daquele dia, e aparece ao lado do que caiu.

## Alternativas

| Alternativa                            | Por que não                                                              |
| -------------------------------------- | ------------------------------------------------------------------------ |
| O maior entre o anunciado e a projeção | Um corte já anunciado continuaria escondido.                             |
| Guardar cada projeção no banco         | Exigiria migração e começaria vazio. Refeita, ela já nasce com 12 meses. |
| Histórico público de cada ativo        | Mais consultas para fora. O recebido já basta e é líquido de imposto.    |

## Consequências

- Sem migração e sem dado novo para fora do computador.
- Ativo comprado há pouco tem pouco histórico; a tela diz quando só há um ano para comparar.
- Quem paga um JCP pequeno e um dividendo grande tem pessimista muito baixa: vale o menor mês.
- Lançar hoje um provento antigo muda a projeção refeita dos meses fechados.
- Por tipo não há projeção: dividendo e JCP entram juntos.

# 0005. CDI do Banco Central para comparar o rendimento

- **Status:** Aceito
- **Data:** 2026-11-19
- **Decisores:** dono do projeto

## Contexto

- **A pergunta:** a pessoa quer saber se a reserva de emergência e a renda fixa rendem bem. A pergunta que todo mundo faz é "quanto do CDI?".
- **O que muda a resposta:** o rendimento vem dos saldos que a pessoa informa, e ela pode informar todo mês ou a cada dois ou três meses. Comparar com o CDI do mês civil daria número errado sempre que o período entre dois saldos não for um mês fechado.
- **Por que é diferente das cotações:** o CDI é público. Buscá-lo não revela nada da carteira, ao contrário das cotações, que mostram os tickers (ADR 0003).

## Decisão

- **Fonte:** série 12 do SGS do Banco Central (CDI diário, % ao dia), pela API pública `api.bcb.gov.br`.
  - Só vai na consulta o código da série e o intervalo de datas.
  - User-Agent genérico, sem proxy do ambiente nem redirect.
  - Resposta limitada e validada.
  - Blocos de até 5 anos (o SGS limita séries diárias a 10 anos por consulta).
- **Sem opt-in por pessoa**, porque não sai dado de ninguém. A busca pode ser desligada para o servidor inteiro com `BENCHMARKS_ENABLED=false`.
- **Cache:** tabela global `index_rates`, sem `user_id`, só com dias já publicados (antes de hoje). Dado fechado não é buscado de novo. O fim do intervalo só é pedido de novo depois de 6 horas.
- **Comparação por período entre saldos informados** (Modified Dietz) contra o CDI composto dia a dia **nos mesmos dias**. O saldo é o do fim do dia, então o período de S a E rende o CDI dos dias úteis d com S ≤ d < E.
- **Saídas:**
  - o último período;
  - os 12 meses (períodos encadeados);
  - na reserva, a média do "% do CDI" de cada investimento, ponderada pelo valor atual.
- **Sem cobertura completa do CDI** no período, não há comparação. A tela segue sem ela, nunca com erro.

## Alternativas consideradas

| Alternativa                                            | Por que não                                                                                                                              |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| CDI mensal (SGS 4391) contra o rendimento do mês civil | Errado quando o saldo não é informado no fim de cada mês, o caso comum.                                                                  |
| Pedir opt-in por pessoa, como nas cotações             | Não há dado da pessoa na consulta; o opt-in só esconderia uma informação útil. O desligamento global atende quem não quer nenhuma saída. |
| Guardar o CDI só em memória                            | Perde tudo a cada reinício e contraria a regra de não rebuscar dado fechado.                                                             |
| Biblioteca de terceiros para o SGS                     | Dependência a mais para uma chamada HTTP simples.                                                                                        |

## Consequências

- **Positivas:**
  - "% do CDI" correto para qualquer frequência de atualização;
  - funciona offline com o que já está guardado;
  - sem dado pessoal saindo.
- **Negativas / custos:**
  - depende da disponibilidade da API do BCB;
  - a reserva com investimentos de frequências diferentes usa média ponderada, que é uma simplificação;
  - comparação só em reais.
- **Revisar quando:**
  - houver indexadores por título (IPCA+, prefixado, % do CDI contratado);
  - entrar o IBOV para a renda variável;
  - houver deploy com política de saída de rede restrita.

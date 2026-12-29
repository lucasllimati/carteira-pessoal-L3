# 0019. Rentabilidade da carteira inteira em reais com o dólar pela PTAX de cada dia

- **Status:** Aceito
- **Data:** 2026-12-08
- **Decisores:** dono do projeto (pendência da fase 2 do plano `2026-11-30-insights-and-charts.md`: "falta o dólar pela PTAX")

## Contexto

A rentabilidade (ADR 0015) sai por moeda: em reais só os ativos em reais, em dólar só os em
dólar. Quem tem exterior não via quanto a carteira inteira rendeu em reais. O dólar como
linha de comparação já existia (`BRL=X`, acréscimo da ADR 0015). O patrimônio em reais
(ADR 0016) usa a PTAX de hoje, o que serve para um número de agora, mas não para uma série:
converter um ponto de 2022 pela taxa de hoje inventaria ganho ou perda.

## Decisão

- **Opção, não regra nova:** `GET /portfolio/returns?currency=BRL&combined=true` devolve a
  carteira inteira em reais; sem `combined`, nada muda. Com `currency=USD`, `combined` é 422.
- **Câmbio datado:** a parte em dólar de cada ponto vale pela PTAX de venda (SGS 1, a porta
  e o cache em memória da ADR 0016) do mesmo dia ou a última até 7 dias antes (fins de
  semana, feriados e a PTAX de hoje ainda não publicada). Nunca a taxa de hoje num ponto antigo.
- **Fluxos:** compras e vendas em dólar entram pela PTAX do dia do negócio; a fórmula da TWR
  (ADR 0015) é a mesma, agora com a soma das duas moedas.
- **Proventos em dólar:** cada aumento do acumulado entra pela PTAX do ponto em que chegou
  (vira caixa e não é reavaliado depois).
- **Dias de cada mercado:** o dia que só a B3 ou só Nova York tem segue com o último valor da
  outra parte (convertido pela PTAX daquele dia).
- **Sem PTAX** para algum dia com dólar (valor, provento ou negócio): nada sai e a resposta
  traz `fx_missing=true`; a tela oferece tentar de novo ou ver só em reais. Um total pela
  metade seria pior que nenhum.
- **Saída de rede:** a PTAX é pedida numa janela fixa (os mesmos 25 anos do CDI e do IPCA, a
  partir de hoje), antes de montar as séries, e só se houver lançamento em dólar. Só o código
  da série e as datas saem; desligada com `BENCHMARKS_ENABLED=false`.
- **Índices:** os de sempre da carteira em reais (CDI, IPCA, Ibovespa, dólar e S&P 500 em reais).
- **Tela:** em reais, quem tem dólar escolhe "Carteira inteira" (padrão) ou "Só em reais" (desde 2026-12-12 o botão diz "Reais + dólar", para não confundir com a soma da renda fixa, ADR 0015).
- **Não é regra fiscal:** a PTAX do imposto no exterior segue em aberto (`docs/fiscal/duvidas.md`, dúvida 1).

## Alternativas consideradas

| Alternativa                                               | Por que não                                                                                  |
| --------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| Converter pela PTAX de hoje                               | Inventa ganho ou perda no passado: um ponto antigo passaria a refletir o dólar de agora      |
| Dólar do Yahoo (`BRL=X`)                                  | Depende do opt-in de cotações e não é taxa oficial (mesmo motivo da ADR 0016)                |
| Tabela com a série da PTAX                                | Mais uma tabela por uns milhares de pontos públicos; o cache em memória do provedor já cobre |
| Somar só o valor de mercado e ignorar o câmbio dos fluxos | Um aporte em dólar com câmbio diferente viraria ganho ou perda                               |
| Pular o dia sem PTAX                                      | O fluxo do dia ficaria sem câmbio; o total sairia errado sem aviso                           |

## Consequências

- **Positivas:**
  - responde "quanto a carteira inteira rendeu em reais", com a variação do dólar incluída;
  - reaproveita a porta, o cache e as defesas da PTAX (ADR 0016) e a TWR (ADR 0015);
  - nada da pessoa sai: só a série e uma janela fixa.
- **Negativas / custos:**
  - a primeira consulta pede até 25 anos de PTAX em blocos de 5; se o prazo de 10 s não
    bastar, a tela pede para tentar de novo;
  - duas séries de valor por pedido (reais e dólar), dentro da mesma trava da rentabilidade;
  - provento entre dois pontos semanais (antes de 5 anos) usa a PTAX do ponto, não a do pagamento.
- **Revisar quando:**
  - o motor fiscal do exterior definir as taxas datadas (pode passar a ser a mesma fonte);
  - a evolução do patrimônio também somar as moedas.

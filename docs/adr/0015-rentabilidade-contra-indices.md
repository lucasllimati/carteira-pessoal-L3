# 0015. Rentabilidade da carteira contra CDI, IPCA e Ibovespa

- **Status:** Aceito
- **Data:** 2026-11-30
- **Decisores:** dono do projeto (pedido: "implemente todas as melhorias sugeridas"; fase 2 do plano `2026-11-30-insights-and-charts.md`)

## Contexto

A evolução mostra aplicado × valor de mercado, mas não responde "minha carteira rendeu mais que o CDI?". Comparar valor com aplicado engana: um aporte grande parece valorização e uma venda parece perda. Os apps de referência mostram a rentabilidade ponderada no tempo contra índices, uma tabela mês a mês e a maior queda. O CDI diário já vem do Banco Central (ADR 0005), e os fechamentos públicos vêm do Yahoo com opt-in (ADR 0006). Faltam o IPCA e o Ibovespa.

## Decisão

- **Taxa ponderada no tempo (TWR), no domínio:** entre dois pontos da série de valor, `r = (valor_final + proventos + vendas) ÷ (valor_inicial + compras) − 1`, encadeado num índice base 100.
  - As compras (com custos, e a subscrição paga) entram no começo do período; as vendas (líquidas) entram no fim. Assim, vender tudo num dia de queda dá a queda do dia, e não −100%, e um aporte grande sobre uma base pequena não vira ganho.
  - Proventos são **retorno**; bonificação, desdobro e grupamento não são fluxo.
  - Sem base (nada investido e nada comprado no período), o período não rende.
  - Saem também a rentabilidade de cada mês (fim contra fim) e a maior queda desde um pico.
- **CDI:** o mesmo cache diário (`index_rates`, ADR 0005), composto nos mesmos dias.
- **IPCA:** variação mensal da série 433 do SGS, com as mesmas defesas do CDI (só o código da série e as datas saem; resposta validada, tamanho limitado, sem redirect).
  - Fica só num **cache em memória** do processo: são poucos pontos, e a tabela `index_rates` exige taxa diária entre 0 e 1%, enquanto o IPCA pode ser negativo ou passar disso.
  - Cada mês entra inteiro a partir do seguinte ao início; o mês ainda não divulgado repete o último índice.
- **Ibovespa (`^BVSP`):** pelo mesmo provedor e cache de fechamentos dos ativos (`price_history`), **só com o opt-in de cotações**. O símbolo começa com `^`, então não ganha o `.SA` dos ativos da B3. Só sai o símbolo do índice.
- **Rota:** `GET /portfolio/returns?currency=` (+ `quotes=true`), atrás de uma trava própria (`get_returns_gate`, 429/503: uma por pessoa e poucas no processo; separada da trava da série de valor, porque a Análise pede as duas juntas), da pessoa e da carteira em uso. Devolve os pontos (carteira, CDI, IPCA e Ibovespa em base 100, e a queda), os meses e os totais.
- **Sem cotações:** o valor de cada dia seria o custo, e a rentabilidade, só proventos e vendas acima do custo. A tela pede para ligar as cotações em vez de mostrar um número enganoso.
- **Preço velho:** para a rentabilidade, o último fechamento vale por mais velho que seja; cair para o custo e voltar criaria uma queda falsa.
- **Provento sem base:** um provento pago depois de vender tudo entra no próximo período com dinheiro investido.
- **Cobertura dos índices:** CDI que começa depois da carteira ou tem buraco, e IPCA com mês faltando no meio, não comparam (o índice some em vez de ficar subestimado). Um índice que só começa depois do primeiro ponto não tem total.
- **Saída de rede:** CDI e IPCA são pedidos numa janela fixa (os mesmos 25 anos da série de valor, a partir de hoje), antes de montar a série, com prazo total de 10 s no Banco Central. Nada do histórico da pessoa vai na consulta.
- **Último ponto:** a carteira usa a cotação de agora; o Ibovespa, o último fechamento.

## Alternativas consideradas

| Alternativa                                              | Por que não                                                                                                    |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Comparar valor de mercado com aplicado (o que já existe) | Aporte vira "ganho" e venda vira "perda"; não dá para comparar com índice                                      |
| Dietz modificado por mês                                 | Precisaria do dia de cada fluxo dentro do mês. Com pontos diários, a TWR por ponto é mais simples e mais exata |
| Guardar o IPCA em `index_rates`                          | Exigiria migração para relaxar `rate >= 0 AND rate < 1`, tudo por uns poucos pontos mensais                    |
| Ibovespa da B3 ou de outra fonte                         | Seria uma fonte nova; o Yahoo já é a fonte opt-in de fechamentos e o símbolo do índice não identifica ninguém  |
| Calcular na web                                          | Contas compostas com divisão precisam de `Decimal` e de testes de domínio (regra money-and-dates)              |

## Consequências

- **Positivas:**
  - responde "rendeu mais que o CDI?" sem confundir aporte com ganho;
  - reaproveita as séries, os caches e as travas que já existem;
  - nada da pessoa sai do servidor: só o código da série e o símbolo do índice.
- **Negativas / custos:**
  - o IPCA é refeito a cada processo, com uma consulta pequena;
  - a TWR com fluxo no começo do período erra pouco num dia de aporte grande e volátil;
  - a queda e o mês usam os pontos da série (semanais antes de 5 anos).
- **Revisar quando:**
  - entrar o dólar convertido pela PTAX (somar as moedas);
  - houver renda fixa marcada a mercado na série;
  - a pessoa pedir rentabilidade por ativo.

## Acréscimo (2026-12-05): dólar e S&P 500

- Mesmo provedor, cache e opt-in do Ibovespa, com os símbolos fixos `BRL=X` e `^GSPC` (lista fechada no provedor; o `^` e o `=` impedem lançamento com esses códigos).
- Na carteira em reais, o S&P 500 é o fechamento vezes o dólar do mesmo dia (ou o último até 5 dias antes). Na carteira em dólar, só o S&P 500.
- O IFIX ficou de fora: a série no provedor atual não foi validada.

## Acréscimo (2026-12-08): carteira inteira em reais

- A soma das moedas, com o dólar pela PTAX de cada dia, está na ADR 0019 (`combined=true`).

## Acréscimo (2026-12-12): ganho em reais

- Além do %, cada mês e cada ano trazem o **ganho em dinheiro**: `valor final − valor inicial − compras + vendas + proventos` entre os pontos da mesma série. A parte dos proventos vem separada.
- Aporte não é ganho, como no %. O ganho do período pedido (`since`) recomeça no primeiro ponto dele.
- O % (TWR) e o ganho em dinheiro podem ter sinais diferentes num mês com aporte grande: o % mede a gestão; o ganho, quanto o patrimônio cresceu sem contar o dinheiro novo.

## Acréscimo (2026-12-12): bolsa com a renda fixa

- A série da bolsa passa a se chamar **Bolsa**. Com `fixed_income=true`, a série soma a renda fixa, o Tesouro e os outros investimentos acompanhados pelo valor (fora a reserva de emergência), na moeda da série: **Bolsa + renda fixa**.
- Cada investimento entra pelo valor do último movimento até a data (aporte, resgate, saldo informado ou encerramento); aportes e resgates são fluxos, como compras e vendas. O primeiro saldo sem aporte antes conta como aporte (não é ganho); resgate sem capital conhecido não move nada.
- O rendimento da renda fixa aparece no dia em que o saldo é informado, não dia a dia. Alternativa rejeitada: marcar na curva todo dia (indexador e taxa nem sempre cadastrados, e a curva diária não é o valor de resgate). Quem informa saldo todo mês vê os meses certos; quem informa raramente vê o rendimento concentrado.
- Investimentos em dólar entram só na série em dólar; na soma de reais + dólar, só os em reais. Sem nenhum negócio na bolsa, a série não começa.

## Acréscimo (2026-12-29): ativos escolhidos ao lado da carteira

- `compare=` (até 3 códigos) põe qualquer ativo com preço no Yahoo ao lado da carteira: da B3, do exterior ou criptomoeda, tenha a pessoa ou não. A moeda sai do formato do código (quatro letras e um número = B3; o resto, dólar), e a série vai para a moeda do gráfico pelo dólar do dia.
- A conta segue a da carteira: proventos brutos reinvestidos na data-ex e desdobramentos sem parecer queda. O cache guarda o preço da época, então os eventos vêm do provedor.
- Se faltar preço, desdobramento ou proventos, ou se o último preço tiver mais de 15 dias, o ativo não compara e a tela diz qual foi. Metade da conta seria um número errado.
- Só com as cotações ligadas; saem só os códigos, com o mesmo período para todos. A escolha não é gravada.
- Ficou na Rentabilidade, e não na Evolução: em dinheiro, um aporte pareceria ganho.

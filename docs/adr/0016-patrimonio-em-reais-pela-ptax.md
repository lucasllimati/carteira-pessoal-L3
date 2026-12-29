# 0016. Patrimônio em reais com o dólar pela PTAX

- **Status:** Aceito
- **Data:** 2026-12-04
- **Decisores:** dono do projeto

## Contexto

O patrimônio líquido da Visão geral somava só reais: investimentos, contas e cartões em
dólar ficavam fora. Para uma visão única falta uma cotação, e a pessoa precisa saber qual.

## Decisão

- **Fonte:** série 1 do SGS do Banco Central (dólar americano, venda, diário: a PTAX), pela
  mesma porta e os mesmos cuidados da ADR 0005 (só o código da série e as datas; resposta
  limitada e validada, entre R$ 0,50 e R$ 100). Desligada com `BENCHMARKS_ENABLED=false`.
- **Qual taxa:** a de venda do último dia publicado nos 20 dias até hoje. A tela mostra a
  data e o valor usado.
- **Só exibição:** `GET /market/ptax` devolve a taxa; a Visão geral converte as partes em
  dólar em centavos inteiros (`convertMoney`, meio para o par) e soma ao patrimônio líquido.
  **Não vale para imposto:** o imposto do exterior usa a PTAX de cada data, não a de hoje
  (acréscimo de 2026-12-18, abaixo).
- **Sem tabela nova:** a taxa fica em memória por processo (6 horas para o mesmo intervalo; falha, 10 minutos).
- **Sem cotação**, o dólar fica fora da soma, a tela avisa e as metas de patrimônio não são
  medidas com o total incompleto.

## Alternativas consideradas

| Alternativa                   | Por que não                                                                                    |
| ----------------------------- | ---------------------------------------------------------------------------------------------- |
| Dólar do Yahoo (indicadores)  | Depende do opt-in de cotações e não é uma taxa oficial.                                        |
| PTAX de compra                | Qualquer uma serve para acompanhar; a de venda é a série mais citada e fica explícita na tela. |
| Guardar o histórico em tabela | Só a taxa do dia é usada; a evolução em dólar convertido pede outra decisão.                   |
| Converter na API              | O patrimônio líquido já é montado na web a partir das respostas existentes.                    |

## Consequências

- **Positivas:** uma visão única com o exterior, sem dado pessoal saindo.
- **Negativas / custos:** depende da API do Banco Central; a conversão é pela taxa do dia, não
  pelo custo histórico.
- **Revisar quando:** a evolução do patrimônio ou a rentabilidade somarem as moedas, ou o
  motor fiscal do exterior definir as taxas datadas. A rentabilidade já soma, com a PTAX de
  cada dia, pela mesma porta (ADR 0019).

## Acréscimo de 2026-12-18: PTAX no imposto do exterior

- **Imposto do exterior** (`GET /tax/foreign`, Lei 14.754/2023, art. 15):
  - usa a PTAX de venda (série 1) do dia de cada compra, venda e provento;
  - não usa a cotação mais recente;
  - decisão do dono, dúvida 1.
- **Série nova, 10813 (PTAX de compra):** converte o imposto pago no exterior (art. 4º, § 2º).
  - `BcbPtaxBuyProvider`, com a mesma porta e os mesmos cuidados.
  - Só é pedida quando algum provento tem imposto retido.
- **Busca:** de 1º/1 do bloco de 5 anos do primeiro lançamento em dólar (nunca antes de 1985) até o fim do ano pedido, em blocos de 5 anos com prazo de 10 s, como o CDI. Todo mundo pede os mesmos intervalos: o cache serve a todos e a data da primeira operação não sai.
- **Dia sem cotação:** vale a última publicada até 7 dias antes (dúvida 27).
- **Sem cotação nesse intervalo:** o ano não é calculado e a tela diz os dias que faltam.
- **Continua sem tabela nova:** a cotação fica em memória por processo.

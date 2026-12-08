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
  **Não vale para imposto:** qual PTAX e qual data usar no exterior segue em aberto
  (`docs/fiscal/duvidas.md`, dúvida 1).
- **Sem tabela nova:** a taxa fica em memória por processo (6 horas para o mesmo intervalo; falha, 10 minutos).
- **Sem cotação**, o dólar fica fora da soma, a tela avisa e as metas de patrimônio não são
  medidas com o total incompleto.

## Alternativas consideradas

| Alternativa | Por que não |
| --- | --- |
| Dólar do Yahoo (indicadores) | Depende do opt-in de cotações e não é uma taxa oficial. |
| PTAX de compra | Qualquer uma serve para acompanhar; a de venda é a série mais citada e fica explícita na tela. |
| Guardar o histórico em tabela | Só a taxa do dia é usada; a evolução em dólar convertido pede outra decisão. |
| Converter na API | O patrimônio líquido já é montado na web a partir das respostas existentes. |

## Consequências

- **Positivas:** uma visão única com o exterior, sem dado pessoal saindo.
- **Negativas / custos:** depende da API do Banco Central; a conversão é pela taxa do dia, não
  pelo custo histórico.
- **Revisar quando:** a evolução do patrimônio ou a rentabilidade somarem as moedas, ou o
  motor fiscal do exterior definir as taxas datadas. A rentabilidade já soma, com a PTAX de
  cada dia, pela mesma porta (ADR 0019).

# 0048. Eventos da B3 com preço oficial, busca diária e uma confirmação

- **Status:** Aceito
- **Data:** 2026-12-27
- **Decisores:** dono do projeto. Pediu que os Eventos da B3 fossem automáticos, "principalmente o preço de bonificação, subscrição", aprovou a busca diária e quis poder editar antes e depois de confirmar.

## Contexto

O ADR 0031 trouxe a busca dos eventos que faltam, só pelo clique, e deixou os preços à mão. Em 27/12/2026 as fontes foram conferidas com empresas e fundos conhecidos:

- **B3:** a rota já usada para os proventos traz `subscriptions`, com preço, proporção, data com e prazo, em ações e FIIs. Só as ofertas recentes.
- **CVM, formulário de referência:** `capital_social_aumento` traz o preço de emissão das bonificações. A tabela existe nos arquivos até 2022; sumiu depois. Os de 2020 e 2022 cobrem de 2017 a 2022.
- **CVM, comunicados (IPE):** título e link de cada fato relevante e aviso aos acionistas. O valor da bonificação está no texto do PDF.

## Decisão

- **Subscrição:** o evento sem custo recebe como sugestão o preço da oferta encerrada até 150 dias antes dele, só quando há uma única oferta possível.
- **Bonificação:** a sugestão vem da tabela da CVM, com a mesma proporção e a data de aprovação perto da data-ex. Sem preço único, o app mostra o link do comunicado e não tenta ler o PDF.
- **Subscrição aberta:** mostra preço, prazo e quantas a posição permite. É aviso, não recomendação.
- **Busca sozinha:** no site, ao abrir Compras e vendas e uma vez por dia para o lembrete da Visão geral, só com as cotações ligadas. No celular, na conferência do dia, só para quem ligou os avisos de preço.
- **Quem grava é a pessoa.** Tudo vem preenchido e editável, com um botão para confirmar o que está marcado. Depois, o evento segue editável como qualquer outro.
- **A CVM só é lida quando falta o valor de alguma bonificação em reais:** são uns 30 MB, uma vez por dia no máximo, em arquivos inteiros. Nenhum código sai para ela.

## Alternativas consideradas

| Alternativa                           | Por que não                                                                                               |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Gravar sem confirmação                | O valor muda o preço médio e o imposto, e a corretora pode ter creditado outra quantidade.                |
| Ler o valor no PDF do comunicado      | Cada empresa escreve de um jeito; um número errado entraria com cara de oficial.                          |
| Guardar o resultado da busca no banco | A B3 e o Yahoo já têm cache de uma hora no servidor, e um resultado guardado envelhece a cada lançamento. |

## Consequências

- **Positivas:** a maior parte dos custos pendentes se resolve com um clique, com a fonte à vista.
- **Negativas / custos:** a rota da B3 não é documentada. Ofertas antigas e bonificações desde 2023 seguem à mão, estas com o link. Nos FIIs não foi confirmado se o preço da B3 já inclui a taxa da oferta: a tela pede para conferir.
- **Revisar quando:** a CVM voltar a publicar a tabela de aumentos de capital, ou a rota da B3 mudar.

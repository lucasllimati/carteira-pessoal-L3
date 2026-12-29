# 0059. Diário de decisões com espera antes de agir

- **Status:** aceito
- **Data:** 2026-12-29

## Contexto

O app guardava o motivo de cada compra (`purchase_reasons`) e lembrava de reler. Faltava o resto da decisão: vender, manter, o que faria sair, e depois saber se ela foi boa. A pessoa pediu tese por ativo, proteção contra impulso e um diário.

## Decisão

1. **A mesma tabela cresce.** `purchase_reasons` ganha tipo (compra, venda, manter), estado (feita, em espera, desistiu), o que faria vender e a revisão. O que já estava escrito vira compra feita.
2. **Espera de 1, 7 ou 30 dias.** No fim, o app pergunta: "Fiz" ou "Desisti". É um lembrete: ele não opera na bolsa e não bloqueia nada. Dá para fazer antes, e isso fica registrado.
3. **Rever julga a decisão, não o preço.** Três respostas (bem, em parte, mal) e o que ensinou.
4. **Uma tela própria** (`/decisoes`, aba de Compras e vendas) e a mesma lista na tela do ativo.
5. **Os números são do processo:** quantas foram revistas e quantas esperaram até o fim. Nada de prêmio por lucro ou por operar mais.

## Alternativas

| Alternativa                        | Por que não                                                                                         |
| ---------------------------------- | --------------------------------------------------------------------------------------------------- |
| Tabela nova                        | Dois lugares para o motivo de uma compra.                                                           |
| Esconder os preços durante a queda | Tira da pessoa um dado dela; a espera resolve sem isso.                                             |
| Ligar cada decisão a uma compra    | Exigiria escolher na lista a cada anotação, e a operação muda quando o extrato é importado de novo. |

## Consequências

- Migração 0109 e exportação v86.
- Há pouca pesquisa direta sobre diário e espera no investimento pessoal: são práticas recomendadas, não garantia de resultado.

# 0025. Proventos pelo histórico do Yahoo, gravados a pedido

- **Status:** Aceito
- **Data:** 2026-12-15

## Contexto

Quem aumenta as compras espera ver os proventos crescerem juntos. Isso não acontecia em dois casos. O provento lançado à mão só com o total não tem de onde recalcular, e o ativo sem provento lançado fica com zero. "Conferir com o Yahoo" já mostrava as duas falhas, mas só lia: acertar centenas de linhas ficava para a pessoa. "Buscar na B3" (ADR 0011) cobre só ações e FIIs.

## Decisão

- `POST /income/yahoo-check` refaz a conferência e grava o que a pessoa escolher. As duas opções são separadas e a tela confirma cada uma:
  - **Lançar o que falta** (`add_missing`): entra como estimado (`origin = 'auto'`) com `per_share` e data com. O total acompanha o ledger pela regra do ADR 0023.
  - **Corrigir o total fixo** (`fix`, a lista dos escolhidos): a tela mostra o antes e o depois de cada um e a pessoa desmarca o que não quer. Só vale para **rendimento de FII em reais**, lançado à mão só com o total e com par certo: com a data com, ou com uma única data-ex nos 31 dias antes do pagamento que nenhum outro pagamento disputa. O do extrato e o que já é por cota nunca mudam.
- **Por que só FII:** sem a data com, o par é um palpite pela data de pagamento. Empresas pagam meses depois e em qualquer ordem, então o palpite trocaria valores certos entre si. No JCP e no exterior, o Yahoo traz o bruto e a pessoa lançou o líquido. Esses a conferência mostra, e a pessoa corrige à mão.
- **O que o Yahoo não diz:** o dia do pagamento (fica a data-ex), o imposto retido (fica o valor do histórico) e o tipo (FII vira rendimento; os outros, dividendo). Por isso é estimado, e o estimado não entra nas linhas do Imposto de renda (caso irpf-005).
- **Quem vale mais:** o real (extrato, planilha ou à mão), depois o anúncio da B3, depois o Yahoo. Quando chega um que vale mais para o mesmo provento, o estimado do Yahoo sai.
- **Pedir de novo é seguro:** os estimados ficam iguais ao histórico e ao ledger de hoje, só nos ativos que o Yahoo respondeu e no período pedido. O que a pessoa excluiu não volta, nem pela outra fonte.
- **Teto:** até 15 mil estimados do Yahoo por pessoa, para sobrar espaço aos reais no limite de 50 mil.
- O estimado sem posição na data com é apagado, e não guardado como o lançado à mão.
- O período vai até 240 meses. Saem só os códigos dos ativos, a cada clique.

## Alternativas

- **Calcular na hora, sem gravar:** as telas passariam a depender do Yahoo a cada abertura, e os códigos sairiam sem um clique.
- **Corrigir todo total fixo de uma vez, sem mostrar cada um:** apagaria um valor que a pessoa pode ter copiado do extrato, e não há desfazer.
- **Uma origem nova (`yahoo`):** toda regra do estimado (imposto, projeção, exclusão) teria de ser repetida. `auto` com `per_share` já distingue os dois.

## Consequências

- Um ativo comprado depois precisa de uma nova conferência para trazer os proventos dele.
- No exterior e nos JCP, o estimado pode ser maior que o recebido.
- O check do banco passa a aceitar `per_share` no estimado (migração 0048). O downgrade apaga esses estimados, que se refazem com um clique.

# 0006. Histórico do valor da carteira por cotações públicas e recálculo

- **Status:** Aceito
- **Data:** 2026-11-19
- **Decisores:** dono do projeto

## Contexto

A tela de Análise mostra o valor de mercado da carteira mês a mês, e não só o valor aplicado. Até aqui nada de valor de mercado era guardado: a cotação era buscada na hora, só com opt-in, e descartada.

O dono pediu que esse histórico ficasse guardado "de forma segura e difícil de acessar, para evitar vazamento".

Restrições:

- dados a terceiros só com opt-in (ADR 0003);
- dado histórico fechado não é rebuscado (pipelines.md);
- não há agendador de tarefas no app;
- várias pessoas da família usam a mesma instalação.

## Decisão

- **Guardar só fechamentos públicos:** ticker, moeda, dia e preço, em `price_history`, uma tabela **global**, sem `user_id` e sem nada de quem tem o ativo. Ao lado, `price_coverage` registra o intervalo já pedido de cada ativo, para um buraco não ser pedido de novo.
- **Pedir a série de cada ativo inteira desde 2000, igual para todos,** e depois só o fim que falta. O começo não depende da primeira compra de quem pede, então o cache não guarda quando alguém comprou. Também não existe pedido do começo depois: num pedido assim, desdobramentos posteriores deixariam o ajuste do provedor pela metade.
- **Sem o opt-in de cotações, a série não lê o cache** (vale o custo): assim, ninguém descobre pela API que ativos outra pessoa da instalação já consultou.
- **Recalcular o valor de cada pessoa a cada pedido,** a partir do ledger já salvo (`positions_at` e `value_series`), no fim de cada mês e hoje. **Nenhuma foto do valor da pessoa é gravada.**
- **Buscar no provedor só o que falta,** só com o opt-in de cotações (`?quotes=true` + header anti-CSRF) e só até ontem. O pedido leva só os códigos. Pedido que falhou não marca a cobertura.
- **Desfazer no adaptador o ajuste de desdobramento do provedor,** porque o ledger guarda as quantidades da época. O pedido sempre traz os eventos até hoje.
- **Limites:** até 300 meses e 300 ativos por série; só os dias perto de cada ponto são lidos; a busca do preço de cada ponto é por bisseção.

## Alternativas consideradas

| Alternativa                                                           | Por que não                                                                                                                                                                                      |
| --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Foto diária da carteira de cada pessoa, cifrada com chave por usuário | O histórico só começaria a partir de agora. Exigiria uma rotina diária (não há agendador), e cada gráfico e soma teria de decifrar tudo antes. Mesmo cifrado, é um dado pessoal novo em repouso. |
| Foto diária sem cifra                                                 | Grava valores da pessoa abertos no banco: o contrário do pedido.                                                                                                                                 |
| Buscar o histórico do provedor a cada visita, sem cache               | Repetiria pedidos ao terceiro (bloqueio, lentidão) e enviaria os códigos a cada visita, contrariando a regra de não rebuscar dado fechado.                                                       |

## Consequências

- **Positivas:**
  - nenhum dado pessoal novo em repouso;
  - o histórico nasce completo, desde a primeira compra, e se corrige sozinho quando um lançamento antigo é incluído ou corrigido;
  - o cache serve a todas as pessoas da instalação.
- **Negativas / custos:**
  - cada visita recalcula a série percorrendo o ledger, dentro dos limites de 300 meses e 300 ativos;
  - no primeiro acesso com muitos ativos, o prazo total do provedor pode cortar a busca, e o resto vem nas visitas seguintes (ativo que falhou espera 15 minutos);
  - a primeira busca de cada ativo baixa a série desde 2000 (até alguns MB por ativo);
  - o extrato da B3 registra desdobramento, grupamento e bonificação na data do crédito, alguns dias depois da data-ex. Um fim de mês nesse intervalo mostra a quantidade antiga com o preço novo;
  - a lista de códigos do cache, visível a quem tem acesso ao banco, mostra que alguém da instalação consultou aquele ativo e até quando; ela fica depois da exclusão da conta, por ser dado público (residual, no threat model);
  - fechamento errado guardado não se corrige sozinho: o runbook `price-cache.md` apaga e rebusca o ativo;
  - o provedor não é oficial e pode mudar o formato;
  - ativos de renda fixa e outros, acompanhados pelo valor, ficam fora desta série.
- **Revisar quando:**
  - o app for aberto a pessoas fora da família, quando o residual do cache pesa mais;
  - o recálculo passar de ~1 s;
  - surgir um provedor oficial de fechamentos;
  - houver agendador.

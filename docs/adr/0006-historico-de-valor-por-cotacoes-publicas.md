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
- **Recalcular o valor de cada pessoa a cada pedido,** a partir do ledger já salvo (`positions_at` e `value_series`), no fim de cada mês e hoje. **Nenhuma foto do valor da pessoa é gravada.**
- **Buscar no provedor só o que falta,** só com o opt-in de cotações (`?quotes=true` + header anti-CSRF) e só até ontem. O pedido leva só os códigos. Pedido que falhou não marca a cobertura.
- **Desfazer no adaptador o ajuste de desdobramento do provedor,** porque o ledger guarda as quantidades da época.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| Foto diária da carteira de cada pessoa, cifrada com chave por usuário | O histórico só começaria a partir de agora. Exigiria uma rotina diária (não há agendador), e cada gráfico e soma teria de decifrar tudo antes. Mesmo cifrado, é um dado pessoal novo em repouso. |
| Foto diária sem cifra | Grava valores da pessoa abertos no banco: o contrário do pedido. |
| Buscar o histórico do provedor a cada visita, sem cache | Repetiria pedidos ao terceiro (bloqueio, lentidão) e enviaria os códigos a cada visita, contrariando a regra de não rebuscar dado fechado. |

## Consequências

- **Positivas:**
  - nenhum dado pessoal novo em repouso;
  - o histórico nasce completo, desde a primeira compra, e se corrige sozinho quando um lançamento antigo é incluído ou corrigido;
  - o cache serve a todas as pessoas da instalação.
- **Negativas / custos:**
  - cada visita recalcula a série percorrendo o ledger, o que é barato até 50 mil lançamentos;
  - no primeiro acesso com muitos ativos, o prazo total do provedor pode cortar a busca, e o resto vem nas visitas seguintes;
  - a lista de códigos do cache mostra que alguém da instalação consultou aquele ativo (residual, no threat model);
  - o provedor não é oficial e pode mudar o formato;
  - ativos de renda fixa e outros, acompanhados pelo valor, ficam fora desta série.
- **Revisar quando:**
  - o app for aberto a pessoas fora da família, quando o residual do cache pesa mais;
  - o recálculo passar de ~1 s;
  - surgir um provedor oficial de fechamentos;
  - houver agendador.

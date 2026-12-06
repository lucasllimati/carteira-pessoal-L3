# DARF pago e avisos: plano

Pedido do dono, em 22/11, sobre a aba Imposto: "isso aqui me notifica se eu preciso pagar imposto, tem como confirmar que foi pago?". Ele aprovou a proposta com "sim".

**Objetivo:**

- marcar o DARF de um mês como pago, com a data e o valor;
- ver a situação de cada mês: a pagar, vencido sem pagamento, pago ou pago a menor;
- ser avisado fora da aba Imposto, no menu e na Visão geral.

## Decisões

- **O pagamento é um fato informado pela pessoa, não um cálculo.**
  - O imposto continua sendo recalculado do ledger a cada consulta (ADR 0007).
  - O pagamento é guardado como o prejuízo inicial: um dado que só a pessoa conhece.
- **Por pessoa, não por carteira.** O DARF é do CPF e o imposto já é só da carteira principal (ADR 0009). Trocar a principal não apaga os pagamentos.
- **O que se guarda:** o mês de apuração e a data do pagamento, mais os valores como estão na guia paga:
  - principal;
  - multa;
  - juros.

  **Sem calcular multa e juros de atraso**: a regra precisa de fonte legal e vigência conferidas (skill `tax-rules`), e fica fora desta entrega.

- **Situação de cada mês (`status`), derivada na consulta:**
  - `nothing_due`: DARF zero e sem pagamento;
  - `due`: a pagar, vence hoje ou depois;
  - `overdue`: venceu sem pagamento;
  - `paid`: principal pago maior ou igual ao DARF calculado;
  - `paid_partial`: principal pago menor que o DARF calculado (o ledger pode ter mudado depois do pagamento).
- **Validação do pagamento:**
  - data entre o primeiro dia do mês de apuração e hoje;
  - principal maior que zero; multa e juros maiores ou iguais a zero;
  - 2 casas decimais e menos de 10^13.
- **API:**
  - `PUT /tax/darf/{AAAA-MM}` grava ou troca o pagamento;
  - `DELETE /tax/darf/{AAAA-MM}` desfaz (404 se não houver);
  - `GET /tax/monthly` traz `payment` e `status` em cada mês.
  - Auditoria `tax.darf_paid` e `tax.darf_unpaid`, sem valores.
  - Exportação v9: `darf_payments`.
- **Avisos na web:**
  - um selo no item "Imposto de renda" do menu e um cartão na Visão geral quando houver DARF a pagar (`due`) ou vencido sem pagamento (`overdue`);
  - "Ocultar valores" respeitado no cartão;
  - chamadas simultâneas de `getMonthlyTax` na mesma aba compartilham o mesmo pedido, porque o `ReportGate` aceita só 1 relatório por pessoa por vez.

## Tarefas

1. **API:**
   - tabela `darf_payments` (migração 0013);
   - repositório, caso de uso com validação e `darf_status`;
   - rotas `PUT`/`DELETE`;
   - `payment` e `status` no mensal;
   - exportação v9;
   - testes: isolamento, validação, status e exclusão em cascata.
2. **Web:**
   - `payDarf`/`unpayDarf` e tipos;
   - `darfAttention` (só os não pagos, com testes);
   - situação e formulário "Marcar como pago" em cada mês;
   - selo no menu e cartão na Visão geral;
   - pedido do mensal compartilhado.
3. **Docs:**
   - dicionário de dados, fluxos, threat model e READMEs;
   - QA no navegador e revisões.

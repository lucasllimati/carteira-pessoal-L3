# datas-001: prazos do ano no imposto de renda

- Fonte (lida em 2026-12-27): [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 021 (de 23/03 a 29/05/2026) e 055 (comprovante até o último dia útil de fevereiro).
- Testes: `apps/api/tests/domain/tax/test_pension.py` e `apps/web/src/lib/agenda.test.ts`.

## Regras

- **Informes:** último dia útil de fevereiro, com os dias úteis do caso darf-002. O próprio dia ainda conta.
- **Declaração:** só o período que a Receita já divulgou (`RETURN_WINDOWS`, em `domain/tax/year_calendar.py`). Sem ele, a tela diz que falta e mostra o do ano anterior como referência. **Todo ano, em março:** acrescentar a linha com o período publicado.
- **PGBL:** último dia útil de dezembro. O dia 31/12 não tem expediente bancário, então é no máximo 30/12.

## Esperado

| Hoje       | Informes                     | Declaração                | PGBL       |
| ---------- | ---------------------------- | ------------------------- | ---------- |
| 15/12/2026 | 26/02/2027 (28/02 é domingo) | 2027, ainda não divulgada | 30/12/2026 |
| 29/05/2026 | 26/02/2027                   | 2026, até 29/05/2026      | 30/12/2026 |
| 30/05/2026 | 26/02/2027                   | 2027, ainda não divulgada | 30/12/2026 |

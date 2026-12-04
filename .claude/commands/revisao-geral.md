---
description: Revisão do projeto por papéis (UX/UI, dados, análise, usuário, QA, investimentos) com um plano priorizado
argument-hint: "[papéis ou área, ex.: ux usuario financas; vazio = pergunta]"
---

Revisão do projeto com os agentes de papéis. Pedido: $ARGUMENTS

1. **Escopo antes de gastar:** cada agente custa uso. Sem papéis ou área no pedido, pergunte quais rodar (sugira `usuario-final` e `ux-ui-reviewer`). "todos" = os seis.
2. Papéis: `ux-ui-reviewer`, `data-engineer`, `data-analyst`, `usuario-final`, `qa-analyst`, `consultor-investimentos`. Segurança, código e imposto já têm `security-auditor`, `code-reviewer` e `tax-validator`.
3. Delegue em paralelo, no máximo 3 por vez, cada um com a área pedida.
4. Junte os achados: remova repetidos, confira no código os de gravidade alta e descarte o que não se confirmar.
5. Salve em `docs/plans/AAAA-MM-DD-revisao-geral.md` (achado, quem apontou, gravidade, esforço, próximo passo), atualize o README da pasta e mostre o top 10. Implemente só o que a pessoa pedir.

# apps/web/src/app/agenda: Agenda (`/agenda`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/agenda` (componente de servidor): título da página e a tela. |
| `load.ts` | Busca faturas dos cartões (deste mês a três à frente e, para trás, até achar uma fatura quitada; um pedido por vez), proventos, gastos previstos, vencimentos de investimentos, prazos dos contratos de aluguel abertos e as ocorrências em aberto dos recorrentes (`GET /finance/recurring/due`, um mês por vez e só os que a janela alcança, sem esperar as faturas nem a previsão, na moeda da conta); os gastos previstos do mês ficam só os que nem um gasto realizou nem um recorrente cobre (`covered_by`); uma fonte que falhe não derruba as outras. `loadNextDays` lê as faturas só deste mês e do próximo e os recorrentes só dos meses que os 7 dias alcançam (quase sempre um), para os "Próximos 7 dias" da Visão geral e do Resumo da semana. |
| `load.test.ts` | Testes do que a Agenda lê dos recorrentes: só as em aberto, a moeda da conta (conta desconhecida fica de fora), um mês por vez e só os da janela, que não esperam a previsão, a falha da previsão ou dos recorrentes sem derrubar o resto e a sessão que expirou. |
| `agenda-view.tsx` | Vencidos sem pagamento, próximos 60 dias (DARF, faturas, proventos registrados ou anunciados, vencimentos de investimentos e aluguéis, recorrentes ainda não lançados) agrupados em hoje, esta semana, este mês e depois, com o total que entra e o que sai por moeda ("inclui estimados" quando algum valor do grupo é estimado), previstos do mês sem dia certo; estados de carregando, vazio, erro parcial e total; respeita "ocultar valores". |
| `year-dates-card.tsx` | "Datas do ano": informes, declaração (só o período já divulgado), PGBL, IPVA e IPTU e a revisão das premissas. |
| `calendar-file.tsx` | Baixa o arquivo de calendário (`.ics`), montado no navegador: a pessoa escolhe os tipos; valores só entram se marcar. DARF, fatura e recorrente que sai avisam na véspera. |
| `calendar-file.test.tsx` | Testes da escolha dos tipos: "Recorrentes" aparece desmarcado e só o que está marcado entra na contagem. |

- Regras da agenda e do arquivo: `lib/agenda.ts`.
- Os DARFs vêm de `components/darf-attention` (o cálculo já roda ao abrir o app).

Além de DARF, faturas e proventos, entram os vencimentos de investimentos com data e valor (renda fixa) e os recorrentes que o mês ainda não lançou (Finanças → Lançamentos): a Agenda só mostra, quem lança, pula ou desfaz é o cartão de Recorrentes.

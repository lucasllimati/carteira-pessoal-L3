# apps/web/src/app/agenda: Agenda (`/agenda`)

| Arquivo             | Para que serve                                                                                                                                                                                                                  |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`          | Rota `/agenda` (componente de servidor): título da página e a tela.                                                                                                                                                             |
| `load.ts`           | Busca faturas dos cartões (do mês anterior a dois à frente, um pedido por vez), proventos, gastos previstos, vencimentos de investimentos e prazos dos contratos de aluguel abertos; uma fonte que falhe não derruba as outras. |
| `agenda-view.tsx`   | Vencidos sem pagamento, próximos 60 dias (DARF, faturas, proventos registrados ou anunciados), previstos do mês sem dia certo; estados de carregando, vazio, erro parcial e total; respeita "ocultar valores".                  |
| `calendar-file.tsx` | Baixa o arquivo de calendário (`.ics`), montado no navegador: a pessoa escolhe os tipos; valores só entram se marcar. DARF e fatura avisam na véspera.                                                                          |

- Regras da agenda e do arquivo: `lib/agenda.ts`.
- Os DARFs vêm de `components/darf-attention` (o cálculo já roda ao abrir o app).

Além de DARF, faturas e proventos, entram os vencimentos de investimentos com data e valor (renda fixa).

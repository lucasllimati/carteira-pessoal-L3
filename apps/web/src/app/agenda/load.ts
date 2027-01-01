/** Busca o que a agenda mostra. Uma fonte que falhe não derruba as outras. */
import { addDays, type AgendaSources, settlesEarlier } from "@/lib/agenda";
import * as api from "@/lib/api";
import { currentMonth, shiftMonth } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import { whenFree } from "@/lib/when-free";

export type AgendaData = Omit<AgendaSources, "darfs"> & {
  /** Gastos previstos do mês sem um gasto que os realize nem um recorrente que os cubra. */
  planned: api.ForecastOccurrence[];
  failed: string[];
};

// Deste mês até três à frente (a janela de 60 dias pode alcançar o terceiro).
const AHEAD = [0, 1, 2, 3];
// A janela da Agenda, em dias a partir de hoje.
const WINDOW_DAYS = 60;
// Para trás, até achar uma fatura quitada (que prova não haver dívida mais antiga).
const MAX_BEHIND = 6;

async function loadInvoices(
  ahead: number[],
  allAccounts: Promise<api.FinanceAccount[]>,
): Promise<AgendaSources["invoices"]> {
  const accounts = await allAccounts;
  const cards = accounts.filter((a) => a.kind === "credit_card" && !a.archived);
  const invoices: AgendaSources["invoices"] = [];
  // Um pedido por vez: cada fatura relê os lançamentos do cartão.
  for (const card of cards) {
    const read = async (offset: number) => {
      const month = shiftMonth(currentMonth(), offset);
      const invoice = await whenFree(() => api.getCardInvoice(card.id, month));
      invoices.push({ ...invoice, card_name: card.name });
      return invoice;
    };
    for (const offset of ahead) await read(offset);
    for (let back = 1; back <= MAX_BEHIND; back += 1) {
      if (settlesEarlier(await read(-back))) break;
    }
  }
  return invoices;
}

/**
 * O que os recorrentes ainda vão lançar: as ocorrências em aberto dos meses da janela, na
 * moeda da conta. Uma já lançada, pulada ou que chegou pelo extrato não é mais "a vir".
 * A leitura é leve (não passa pela fila dos relatórios): não espera as faturas nem a
 * previsão, só lê um mês de cada vez.
 */
async function loadRecurring(
  ahead: number[],
  allAccounts: Promise<api.FinanceAccount[]>,
  until: string,
): Promise<NonNullable<AgendaSources["recurring"]>> {
  const accounts = await allAccounts;
  const currency = new Map(accounts.map((a) => [a.id, a.currency]));
  const open: NonNullable<AgendaSources["recurring"]> = [];
  for (const offset of ahead) {
    const month = shiftMonth(currentMonth(), offset);
    // Mês que só começa depois da janela não traz nada para mostrar.
    if (`${month}-01` > until) continue;
    const due = await whenFree(() => api.getRecurringDue(month));
    for (const item of due) {
      const money = currency.get(item.account_id);
      // Conta que a lista não trouxe (criada agora): sem moeda certa, fica para a próxima leitura.
      if (item.state !== "open" || money === undefined) continue;
      open.push({
        id: item.recurring_id,
        description: item.description,
        date: item.date,
        amount: item.amount,
        currency: money,
      });
    }
  }
  return open;
}

/** Espera a leitura acabar, bem ou mal: só a ordem importa, o erro é de quem a pediu. */
const finished = (read: Promise<unknown>) =>
  read.then(
    () => undefined,
    () => undefined,
  );

export async function loadAgenda(
  ahead: number[] = AHEAD,
  days: number = WINDOW_DAYS,
): Promise<AgendaData> {
  const accounts = api.listFinanceAccounts();
  const bills = loadInvoices(ahead, accounts);
  // Depois das faturas: as duas leituras são de Finanças e disputariam a mesma vez.
  const projection = finished(bills).then(() =>
    whenFree(() => api.getForecastProjection(currentMonth())),
  );
  const [
    invoices,
    income,
    forecast,
    holdings,
    lending,
    recurring,
    receivables,
    payables,
    yearDates,
  ] = await Promise.allSettled([
    bills,
    api.getIncome(),
    projection,
    api.listHoldings(),
    api.getLending(),
    loadRecurring(ahead, accounts, addDays(todayIso(), days)),
    whenFree(api.getReceivables),
    whenFree(api.getPayables),
    api.getYearDates(),
  ]);
  const results = [
    invoices,
    income,
    forecast,
    holdings,
    lending,
    recurring,
    receivables,
    payables,
    yearDates,
  ];
  // Sem sessão ou sem servidor, a tela inteira trata (login ou aviso).
  for (const result of results) {
    if (result.status === "rejected" && result.reason instanceof api.UnauthorizedError) {
      throw result.reason;
    }
  }
  if (results.every((r) => r.status === "rejected")) {
    throw (invoices as PromiseRejectedResult).reason;
  }
  const names = [
    "faturas de cartão",
    "proventos",
    "gastos previstos",
    "vencimentos",
    "aluguéis",
    "recorrentes",
    "dinheiro a receber",
    "dinheiro a pagar",
    "datas do imposto de renda",
  ];
  return {
    invoices: invoices.status === "fulfilled" ? invoices.value : [],
    events: income.status === "fulfilled" ? income.value.events : [],
    announced: income.status === "fulfilled" ? income.value.announced : [],
    planned:
      forecast.status === "fulfilled"
        ? // Realizada ou coberta por um recorrente (que já aparece na lista com dia): fora.
          forecast.value.occurrences.filter((o) => o.realized === null && o.covered_by === null)
        : [],
    holdings: holdings.status === "fulfilled" ? holdings.value : [],
    lending: lending.status === "fulfilled" ? lending.value.open : [],
    recurring: recurring.status === "fulfilled" ? recurring.value : [],
    receivables:
      receivables.status === "fulfilled"
        ? receivables.value.open.flatMap(
            ({ id, who, note, expense, remind_on, amount, currency }) =>
              id && who && remind_on
                ? [{ id, who, what: note ?? expense?.description, remind_on, amount, currency }]
                : [],
          )
        : [],
    payables:
      payables.status === "fulfilled"
        ? payables.value.open.flatMap(({ id, who, remind_on, amount }) =>
            remind_on ? [{ id, who, remind_on, amount }] : [],
          )
        : [],
    yearDates: yearDates.status === "fulfilled" ? yearDates.value : null,
    failed: names.filter((_, index) => results[index].status === "rejected"),
  };
}

/**
 * Para "Próximos 7 dias" da Visão geral: as faturas só deste mês e do próximo e os
 * recorrentes só dos meses que os 7 dias alcançam (quase sempre um), para abrir a tela com
 * menos leituras de Finanças.
 */
export const loadNextDays = () => loadAgenda([0, 1], 7);

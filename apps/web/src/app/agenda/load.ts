/** Busca o que a agenda mostra. Uma fonte que falhe não derruba as outras. */
import { type AgendaSources, settlesEarlier } from "@/lib/agenda";
import * as api from "@/lib/api";
import { currentMonth, shiftMonth } from "@/lib/finance";

export type AgendaData = Omit<AgendaSources, "darfs"> & {
  /** Gastos previstos do mês ainda sem um gasto que os realize (não têm dia certo). */
  planned: api.ForecastOccurrence[];
  failed: string[];
};

const ATTEMPTS = 4;
const WAIT_MS = 500;

/**
 * Finanças atende uma leitura pesada por pessoa de cada vez (429), e o menu também lê
 * ao abrir o app: espera um pouco e tenta de novo. Só leituras passam por aqui.
 */
async function whenFree<T>(read: () => Promise<T>): Promise<T> {
  for (let attempt = 1; ; attempt += 1) {
    try {
      return await read();
    } catch (error) {
      if (!(error instanceof api.ApiError) || attempt === ATTEMPTS) throw error;
      await new Promise((resolve) => setTimeout(resolve, attempt * WAIT_MS));
    }
  }
}

// Deste mês até três à frente (a janela de 60 dias pode alcançar o terceiro).
const AHEAD = [0, 1, 2, 3];
// Para trás, até achar uma fatura quitada (que prova não haver dívida mais antiga).
const MAX_BEHIND = 6;

async function loadInvoices(ahead: number[]): Promise<AgendaSources["invoices"]> {
  const accounts = await api.listFinanceAccounts();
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

export async function loadAgenda(ahead: number[] = AHEAD): Promise<AgendaData> {
  const bills = loadInvoices(ahead);
  const [invoices, income, forecast, holdings, lending] = await Promise.allSettled([
    bills,
    api.getIncome(),
    // Depois das faturas: as duas leituras são de Finanças e disputariam a mesma vez.
    bills
      .catch(() => undefined)
      .then(() => whenFree(() => api.getForecastProjection(currentMonth()))),
    api.listHoldings(),
    api.getLending(),
  ]);
  const results = [invoices, income, forecast, holdings, lending];
  // Sem sessão ou sem servidor, a tela inteira trata (login ou aviso).
  for (const result of results) {
    if (result.status === "rejected" && result.reason instanceof api.UnauthorizedError) {
      throw result.reason;
    }
  }
  if (results.every((r) => r.status === "rejected")) {
    throw (invoices as PromiseRejectedResult).reason;
  }
  const names = ["faturas de cartão", "proventos", "gastos previstos", "vencimentos", "aluguéis"];
  return {
    invoices: invoices.status === "fulfilled" ? invoices.value : [],
    events: income.status === "fulfilled" ? income.value.events : [],
    announced: income.status === "fulfilled" ? income.value.announced : [],
    planned:
      forecast.status === "fulfilled"
        ? forecast.value.occurrences.filter((o) => o.realized === null)
        : [],
    holdings: holdings.status === "fulfilled" ? holdings.value : [],
    lending: lending.status === "fulfilled" ? lending.value.open : [],
    failed: names.filter((_, index) => results[index].status === "rejected"),
  };
}

/**
 * Para "Próximos 7 dias" da Visão geral: as faturas só deste mês e do próximo (a janela
 * curta não alcança mais), para abrir a tela com menos leituras de Finanças.
 */
export const loadNextDays = () => loadAgenda([0, 1]);

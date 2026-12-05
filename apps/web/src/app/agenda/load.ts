/** Busca o que a agenda mostra. Uma fonte que falhe não derruba as outras. */
import type { AgendaSources } from "@/lib/agenda";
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

// Mês anterior (fatura vencida) até dois à frente (a janela de 60 dias).
const INVOICE_MONTHS = [-1, 0, 1, 2];

async function loadInvoices(): Promise<AgendaSources["invoices"]> {
  const accounts = await api.listFinanceAccounts();
  const cards = accounts.filter((a) => a.kind === "credit_card" && !a.archived);
  const invoices: AgendaSources["invoices"] = [];
  // Um pedido por vez: cada fatura relê os lançamentos do cartão.
  for (const card of cards) {
    for (const offset of INVOICE_MONTHS) {
      const month = shiftMonth(currentMonth(), offset);
      const invoice = await whenFree(() => api.getCardInvoice(card.id, month));
      invoices.push({ ...invoice, card_name: card.name });
    }
  }
  return invoices;
}

export async function loadAgenda(): Promise<AgendaData> {
  const bills = loadInvoices();
  const [invoices, income, forecast, holdings] = await Promise.allSettled([
    bills,
    api.getIncome(),
    // Depois das faturas: as duas leituras são de Finanças e disputariam a mesma vez.
    bills
      .catch(() => undefined)
      .then(() => whenFree(() => api.getForecastProjection(currentMonth()))),
    api.listHoldings(),
  ]);
  const results = [invoices, income, forecast, holdings];
  // Sem sessão ou sem servidor, a tela inteira trata (login ou aviso).
  for (const result of results) {
    if (result.status === "rejected" && result.reason instanceof api.UnauthorizedError) {
      throw result.reason;
    }
  }
  if (results.every((r) => r.status === "rejected")) {
    throw (invoices as PromiseRejectedResult).reason;
  }
  const names = ["faturas de cartão", "proventos", "gastos previstos", "vencimentos"];
  return {
    invoices: invoices.status === "fulfilled" ? invoices.value : [],
    events: income.status === "fulfilled" ? income.value.events : [],
    announced: income.status === "fulfilled" ? income.value.announced : [],
    planned:
      forecast.status === "fulfilled"
        ? forecast.value.occurrences.filter((o) => o.realized === null)
        : [],
    holdings: holdings.status === "fulfilled" ? holdings.value : [],
    failed: names.filter((_, index) => results[index].status === "rejected"),
  };
}

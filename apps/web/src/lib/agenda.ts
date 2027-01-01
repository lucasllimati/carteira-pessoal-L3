/**
 * Agenda: o que vence ou entra nos próximos dias (DARF, faturas de cartão, proventos,
 * vencimentos de investimentos e lançamentos recorrentes ainda não confirmados),
 * montada no navegador com o que a API já entrega, e o arquivo de calendário (.ics) com
 * lembrete. O arquivo só leva valores se a pessoa pedir: o calendário pode sincronizar
 * com um serviço de fora.
 */
import type { IncomeKind, YearDates } from "./api";
import { TO_CHECK } from "./cost-gaps";
import { subtractMoney, sumMoney, toCents } from "./decimal";
import { GROSS_NOTE } from "./fixed-income";
import type { CurrencyCode } from "./format";

export type AgendaKind =
  "darf" | "invoice" | "income" | "maturity" | "recurring" | "receivable" | "payable" | "tax";

export type AgendaItem = {
  id: string;
  kind: AgendaKind;
  date: string;
  title: string;
  /** Nulo: só uma data, sem dinheiro (prazos do imposto de renda). */
  amount: string | null;
  currency: CurrencyCode;
  /** Valor estimado (anúncio da B3), a conferir. */
  estimated: boolean;
  /** De onde vem o valor estimado, quando não é óbvio (vencimentos, DARF a conferir). */
  note?: string;
  /** De quem se cobra ou a quem se paga: a mesma pessoa vira uma linha só. */
  who?: string;
  /** Do que é a cobrança. */
  what?: string | null;
  /** Entra ou sai, quando o tipo não decide (recorrente: pelo sinal do modelo). */
  incoming?: boolean;
};

export type AgendaSources = {
  /** Contratos de aluguel ainda abertos (`due_on` é o fim do prazo). */
  lending?: {
    id: string;
    ticker: string;
    lender: boolean;
    due_on: string;
    contract_value: string;
  }[];
  holdings?: {
    id: string;
    name: string;
    currency: CurrencyCode;
    current_value: string;
    closed: boolean;
    maturity_date: string | null;
    /** Projeção na curva (ADR 0020): estimativa bruta, antes do IR. */
    projection?: { at_maturity: string | null } | null;
  }[];
  /** Ocorrências em aberto dos recorrentes (`amount` com sinal: negativo é saída). */
  recurring?: {
    id: string;
    description: string;
    date: string;
    amount: string;
    currency: CurrencyCode;
  }[];
  /** O que alguém deve à pessoa, com o dia de cobrar. */
  receivables?: {
    id: string;
    who: string;
    /** O gasto ou a observação: diferencia as cobranças da mesma pessoa. */
    what?: string | null;
    remind_on: string;
    amount: string;
    currency: CurrencyCode;
  }[];
  /** O que a pessoa deve a alguém, com o dia de pagar. */
  payables?: { id: string; who: string; remind_on: string; amount: string }[];
  yearDates?: YearDates | null;
  /** `uncertain`: falta o custo de uma venda, e o valor pode mudar. */
  darfs: { month: string; due_date: string | null; darf: string; uncertain?: boolean }[];
  invoices: {
    card_id: string;
    card_name: string;
    month: string;
    /** Dia do fechamento. */
    closing?: string;
    due: string;
    total: string;
    paid: string;
    status: "open" | "closed" | "paid" | "overdue";
    currency: CurrencyCode;
  }[];
  events: {
    id: string;
    ticker: string;
    kind: IncomeKind;
    pay_date: string;
    amount: string;
    currency: CurrencyCode;
    source: string;
  }[];
  announced: {
    ticker: string;
    kind: IncomeKind;
    com_date: string;
    pay_date: string;
    amount: string | null;
  }[];
};

export const AGENDA_KIND_LABEL: Record<AgendaKind, string> = {
  darf: "DARF",
  invoice: "Faturas de cartão",
  income: "Proventos",
  maturity: "Vencimentos",
  recurring: "Recorrentes",
  receivable: "A receber",
  payable: "A pagar a alguém",
  tax: "Imposto de renda",
};

const INCOME_NAME: Record<IncomeKind, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento",
  outro: "Provento",
};

export function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function darfItems(darfs: AgendaSources["darfs"]): AgendaItem[] {
  return darfs.flatMap((d) =>
    d.due_date === null
      ? []
      : {
          id: `darf-${d.month}`,
          kind: "darf" as const,
          date: d.due_date,
          title: `DARF de ${d.month.slice(5, 7)}/${d.month.slice(0, 4)}`,
          amount: d.darf,
          currency: "BRL" as const,
          estimated: d.uncertain === true,
          ...(d.uncertain ? { note: TO_CHECK } : {}),
        },
  );
}

function invoiceItems(invoices: AgendaSources["invoices"]): AgendaItem[] {
  return invoices.flatMap((i) => {
    const owed = subtractMoney(i.total, i.paid);
    if (toCents(owed) <= 0) return [];
    return {
      id: `invoice-${i.card_id}-${i.month}`,
      kind: "invoice" as const,
      date: i.due,
      title: `Fatura ${i.card_name}`,
      amount: owed,
      currency: i.currency,
      // Fatura aberta ainda pode crescer até o fechamento.
      estimated: i.status === "open",
    };
  });
}

/** O pagamento do cartão é acumulado: uma fatura com compras e sem nada a pagar prova que
 * não há dívida anterior a ela. */
export function settlesEarlier(invoice: { total: string; paid: string }): boolean {
  return toCents(invoice.total) > 0 && toCents(subtractMoney(invoice.total, invoice.paid)) <= 0;
}

/** Investimento com vencimento informado e ainda com valor: pela projeção na curva,
 * quando há indexador, ou pelo último saldo informado. */
function maturityItems(holdings: NonNullable<AgendaSources["holdings"]>): AgendaItem[] {
  return holdings.flatMap((h) => {
    if (h.maturity_date === null || h.closed) return [];
    const projected = h.projection?.at_maturity ?? null;
    return {
      id: `maturity-${h.id}`,
      kind: "maturity" as const,
      date: h.maturity_date,
      title: h.name,
      amount: projected ?? h.current_value,
      currency: h.currency,
      estimated: true,
      note: projected ? GROSS_NOTE : "último saldo informado",
    };
  });
}

/** Contrato de aluguel aberto: o prazo é um vencimento; o valor é o do contrato (estimado). */
function lendingItems(lending: NonNullable<AgendaSources["lending"]>): AgendaItem[] {
  return lending.map((c) => ({
    id: `lending-${c.id}`,
    kind: "maturity" as const,
    date: c.due_on,
    title: `Aluguel de ${c.ticker} (${c.lender ? "emprestado" : "tomado"})`,
    amount: c.contract_value,
    currency: "BRL" as const,
    estimated: true,
  }));
}

/** Ocorrência que o recorrente ainda não lançou: vale o valor do modelo (estimado). */
function recurringItems(recurring: NonNullable<AgendaSources["recurring"]>): AgendaItem[] {
  return recurring.map((r) => {
    const incoming = toCents(r.amount) > 0;
    return {
      id: `recurring-${r.id}-${r.date}`,
      kind: "recurring" as const,
      date: r.date,
      title: r.description,
      amount: incoming ? r.amount : r.amount.replace(/^-/, ""),
      currency: r.currency,
      estimated: true,
      note: "recorrente, ainda não lançado",
      incoming,
    };
  });
}

/** Lembrete de cobrar: o que passou do dia continua em "hoje" até a pessoa resolver. */
function receivableItems(
  receivables: NonNullable<AgendaSources["receivables"]>,
  today: string,
): AgendaItem[] {
  return receivables.map((r) => ({
    id: `receivable-${r.id}`,
    kind: "receivable" as const,
    date: r.remind_on < today ? today : r.remind_on,
    title: `Cobrar ${r.who}`,
    who: r.who,
    what: r.what,
    amount: r.amount,
    currency: r.currency,
    estimated: false,
    incoming: true,
  }));
}

function payableItems(
  payables: NonNullable<AgendaSources["payables"]>,
  today: string,
): AgendaItem[] {
  return payables.map((p) => ({
    id: `payable-${p.id}`,
    kind: "payable" as const,
    date: p.remind_on < today ? today : p.remind_on,
    title: `Pagar ${p.who}`,
    who: p.who,
    amount: p.amount,
    currency: "BRL",
    estimated: false,
    incoming: false,
  }));
}

/** Informes e declaração. Sem o período divulgado pela Receita, a declaração não entra. */
function taxItems(dates: YearDates | null | undefined): AgendaItem[] {
  if (!dates) return [];
  const item = (id: string, date: string, title: string): AgendaItem => ({
    id: `tax-${id}`,
    kind: "tax",
    date,
    title,
    amount: null,
    currency: "BRL",
    estimated: false,
  });
  const { window } = dates;
  return [
    item(
      `statements-${dates.statements_due}`,
      dates.statements_due,
      "Prazo para você receber os informes de rendimentos",
    ),
    ...(window
      ? [
          item(`start-${window.year}`, window.start, `Começa a entrega do IRPF ${window.year}`),
          item(`end-${window.year}`, window.end, `Último dia para entregar o IRPF ${window.year}`),
        ]
      : []),
  ];
}

function incomeItems(sources: AgendaSources): AgendaItem[] {
  const key = (ticker: string, kind: string, date: string) => `${ticker}|${kind}|${date}`;
  const recorded = new Set(sources.events.map((e) => key(e.ticker, e.kind, e.pay_date)));
  const events = sources.events.map((e) => ({
    id: `income-${e.id}`,
    kind: "income" as const,
    date: e.pay_date,
    title: `${INCOME_NAME[e.kind]} de ${e.ticker}`,
    amount: e.amount,
    currency: e.currency,
    estimated: e.source === "auto",
  }));
  const announced = sources.announced.flatMap((a) =>
    a.amount === null || recorded.has(key(a.ticker, a.kind, a.pay_date))
      ? []
      : {
          id: `announced-${a.ticker}-${a.kind}-${a.com_date}-${a.pay_date}`,
          kind: "income" as const,
          date: a.pay_date,
          title: `${INCOME_NAME[a.kind]} de ${a.ticker}`,
          amount: a.amount,
          currency: "BRL" as const,
          estimated: true,
        },
  );
  return [...events, ...announced];
}

/**
 * Atrasados (DARF e fatura sem pagamento, vencimento ainda com valor) e o que vem de hoje até
 * `days` dias. Recorrente em aberto só entra quando ainda vem: o que passou sem confirmar fica
 * na lista de Finanças, não vira "vencido".
 */
export function buildAgenda(sources: AgendaSources, today: string, days: number) {
  const until = addDays(today, days);
  const all = [
    ...darfItems(sources.darfs),
    ...invoiceItems(sources.invoices),
    ...incomeItems(sources),
    ...maturityItems(sources.holdings ?? []),
    ...lendingItems(sources.lending ?? []),
    ...recurringItems(sources.recurring ?? []),
    ...receivableItems(sources.receivables ?? [], today),
    ...payableItems(sources.payables ?? [], today),
    ...taxItems(sources.yearDates),
  ].sort((a, b) => a.date.localeCompare(b.date) || a.title.localeCompare(b.title));
  return {
    overdue: all.filter((i) => !["income", "recurring", "tax"].includes(i.kind) && i.date < today),
    upcoming: all.filter((i) => i.date >= today && i.date <= until),
  };
}

/** Provento e vencimento entram na conta; DARF e fatura saem; recorrente vai pelo sinal. */
export function isIncoming(item: AgendaItem): boolean {
  return item.incoming ?? (item.kind === "income" || item.kind === "maturity");
}

export type AgendaGroupTotal = { currency: CurrencyCode; incoming: string; outgoing: string };
export type AgendaGroup = {
  key: "today" | "week" | "month" | "later";
  label: string;
  items: AgendaItem[];
  totals: AgendaGroupTotal[];
  /** Algum valor do grupo é estimado (fatura aberta, provento anunciado, vencimento na curva, recorrente, DARF a conferir). */
  estimated: boolean;
};

const GROUP_LABELS: Record<AgendaGroup["key"], string> = {
  today: "Hoje",
  week: "Esta semana",
  month: "Este mês",
  later: "Depois",
};

/**
 * Agrupa o que vem (já ordenado por data) em hoje, o resto da semana (até domingo), o resto
 * do mês e depois, com o total que entra e o que sai por moeda. Grupo vazio não aparece.
 */
export function groupAgenda(items: AgendaItem[], today: string): AgendaGroup[] {
  const weekday = new Date(`${today}T00:00:00Z`).getUTCDay();
  const weekEnd = addDays(today, (7 - weekday) % 7);
  const month = today.slice(0, 7);
  const keyOf = (date: string): AgendaGroup["key"] => {
    if (date <= today) return "today";
    if (date <= weekEnd) return "week";
    if (date.slice(0, 7) === month) return "month";
    return "later";
  };
  const order: AgendaGroup["key"][] = ["today", "week", "month", "later"];
  return order
    .map((key) => {
      const own = items.filter((i) => keyOf(i.date) === key);
      const currencies = [...new Set(own.map((i) => i.currency))].sort();
      const totals = currencies.map((currency) => {
        const mine = own.filter((i) => i.currency === currency);
        const values = (items: AgendaItem[]) => sumMoney(items.map((i) => i.amount ?? "0.00"));
        return {
          currency,
          incoming: values(mine.filter(isIncoming)),
          outgoing: values(mine.filter((i) => !isIncoming(i))),
        };
      });
      return {
        key,
        label: GROUP_LABELS[key],
        items: own,
        totals,
        estimated: own.some((i) => i.estimated),
      };
    })
    .filter((g) => g.items.length > 0);
}

/** Uma linha dos próximos dias; `parts`, quando ela soma várias cobranças da mesma pessoa. */
export type NextDayItem = AgendaItem & { overdue: boolean; parts?: AgendaItem[] };

/**
 * "Próximos dias" da Visão geral: o que venceu e não foi pago primeiro (marcado), depois o
 * que vem, até `limit` itens; `more` conta o que ficou de fora (está na Agenda). As cobranças
 * da mesma pessoa viram uma linha com a soma (`parts` guarda cada uma) e `totals` soma tudo,
 * inclusive o que ficou de fora.
 */
export function nextDays(
  agenda: { overdue: AgendaItem[]; upcoming: AgendaItem[] },
  limit = 5,
): {
  items: NextDayItem[];
  more: number;
  totals: { currency: CurrencyCode; incoming: string; outgoing: string }[];
} {
  const each = [
    ...agenda.overdue.map((item) => ({ ...item, overdue: true })),
    ...agenda.upcoming.map((item) => ({ ...item, overdue: false })),
  ];
  const all: NextDayItem[] = [];
  for (const item of each) {
    const same =
      item.who === undefined
        ? undefined
        : all.find(
            (other) =>
              other.who === item.who &&
              other.kind === item.kind &&
              other.currency === item.currency &&
              other.overdue === item.overdue,
          );
    if (!same) {
      all.push({ ...item });
      continue;
    }
    same.parts = [...(same.parts ?? [{ ...same }]), item];
    same.amount = sumMoney(same.parts.map((part) => part.amount ?? "0.00"));
  }
  const totals = [...new Set(each.map((item) => item.currency))].sort().map((currency) => {
    const sum = (incoming: boolean) =>
      sumMoney(
        each
          .filter((item) => item.currency === currency && isIncoming(item) === incoming)
          .map((item) => item.amount ?? "0.00"),
      );
    return { currency, incoming: sum(true), outgoing: sum(false) };
  });
  return { items: all.slice(0, limit), more: Math.max(0, all.length - limit), totals };
}

const MAX_LINE = 75;

/** Texto de um campo iCalendar (RFC 5545 §3.3.11). */
const escapeText = (text: string) =>
  text
    .replace(/\\/g, "\\\\")
    .replace(/;/g, "\\;")
    .replace(/,/g, "\\,")
    .replace(/\r\n|\r|\n/g, "\\n");

/** Linhas de até 75 bytes; a continuação começa com um espaço (RFC 5545 §3.1). */
function fold(line: string): string {
  const encoder = new TextEncoder();
  const parts: string[] = [];
  let current = "";
  for (const char of line) {
    if (encoder.encode(current + char).length > MAX_LINE) {
      parts.push(current);
      current = " ";
    }
    current += char;
  }
  parts.push(current);
  return parts.join("\r\n");
}

const compact = (isoDate: string) => isoDate.replace(/-/g, "");

export function toIcs(
  items: AgendaItem[],
  options: {
    stamp: string;
    withValues: boolean;
    format: (amount: string, currency: CurrencyCode) => string;
  },
): string {
  const stamp = options.stamp.replace(/[-:]/g, "").replace(/\.\d+/, "");
  const events = items.flatMap((item) => {
    const value =
      options.withValues && item.amount !== null
        ? `: ${options.format(item.amount, item.currency)}`
        : "";
    // Provento (e recorrente que entra) só aparece no dia: não "vence" nem avisa.
    const collect = item.kind === "receivable";
    const arrives =
      collect || item.kind === "income" || (item.kind === "recurring" && isIncoming(item));
    // O calendário pode sincronizar com um serviço de fora: quem deve não vai no arquivo.
    const pay = item.kind === "payable";
    const title = collect ? "Cobrar dinheiro a receber" : pay ? "Pagar o que devo" : item.title;
    const due = arrives || pay || item.kind === "tax" ? "" : " vence";
    // A nota do recorrente ("ainda não lançado") envelheceria no calendário depois do lançamento.
    const note = item.kind === "recurring" ? "recorrente" : (item.note ?? "estimado");
    const estimated = item.estimated ? ` (${note})` : "";
    const summary = escapeText(`${title}${due}${value}${estimated}`);
    // O que se paga avisa na véspera, às 9h.
    const alarm = arrives
      ? []
      : [
          "BEGIN:VALARM",
          "ACTION:DISPLAY",
          `DESCRIPTION:${summary}`,
          "TRIGGER:-PT15H",
          "END:VALARM",
        ];
    return [
      "BEGIN:VEVENT",
      `UID:${item.id}@carteira`,
      `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${compact(item.date)}`,
      `DTEND;VALUE=DATE:${compact(addDays(item.date, 1))}`,
      `SUMMARY:${summary}`,
      "TRANSP:TRANSPARENT",
      ...alarm,
      "END:VEVENT",
    ];
  });
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Carteira Pessoal//Agenda//PT-BR",
    "CALSCALE:GREGORIAN",
    ...events,
    "END:VCALENDAR",
  ];
  return `${lines.map(fold).join("\r\n")}\r\n`;
}

import { expect, it } from "vitest";

import { buildAgenda, isIncoming, toIcs } from "./agenda";
import type { FinanceTransaction, Receivable } from "./api";
import {
  chargeMessage,
  LATER,
  byPerson,
  owedSince,
  remindText,
  totalsByCurrency,
  waitText,
} from "./receivables";

const TODAY = "2026-12-26";
const owed = (over: Partial<Receivable>): Receivable => ({
  id: "r",
  who: "Bia",
  note: "almoço",
  amount: "50.00",
  currency: "BRL",
  remind_on: TODAY,
  monthly: false,
  settled_on: null,
  expense: null,
  since: "2026-12-01",
  given_up_on: null,
  payment: null,
  ...over,
});

it("diz quando cobrar", () => {
  expect(remindText(null, TODAY)).toEqual({ text: "Sem lembrete", due: false });
  expect(remindText(TODAY, TODAY)).toEqual({ text: "Cobrar hoje", due: true });
  expect(remindText("2026-12-27", TODAY).text).toBe("Cobrar amanhã");
  expect(remindText("2027-01-05", TODAY).text).toBe("Cobrar em 05/01/2027 (10 dias)");
  expect(remindText("2026-12-20", TODAY)).toMatchObject({ due: true });
});

it("lembra de novo a partir de hoje, sem pular o mês curto", () => {
  expect(LATER.map((option) => option.from("2027-01-31"))).toEqual([
    "2027-02-03",
    "2027-02-07",
    "2027-02-28",
  ]);
});

it("soma por moeda e por pessoa, juntando maiúscula e minúscula", () => {
  const items = [
    owed({ amount: "50.10" }),
    owed({ who: "bia", amount: "20.00" }),
    owed({ who: "Caio" }),
    owed({ who: null, amount: "5.00", currency: "USD" }),
  ];
  expect(totalsByCurrency(items)).toEqual([
    { currency: "BRL", total: "120.10" },
    { currency: "USD", total: "5.00" },
  ]);
  expect(byPerson(items)[0]).toEqual({
    who: "Bia",
    totals: [{ currency: "BRL", total: "70.10" }],
    brl: "70.10",
  });
});

it("diz há quanto tempo falta o mais antigo", () => {
  expect(owedSince([])).toBeNull();
  expect(owedSince([owed({}), owed({ since: "2026-08-20" })])).toBe("2026-08-20");
  expect(waitText(TODAY, TODAY)).toBe("menos de 1 dia");
  expect(waitText("2026-12-25", TODAY)).toBe("1 dia");
  expect(waitText("2026-08-20", TODAY)).toBe("4 meses");
});

it("escreve a mensagem com o motivo ou o nome do gasto", () => {
  expect(chargeMessage(owed({}))).toMatch(/^Oi, Bia! .*R\$\s50,00 para me devolver \(almoço\)\./);
  const expense = { description: "Amazon", title: "Aspirador" } as FinanceTransaction;
  expect(chargeMessage(owed({ who: null, note: null, expense }))).toMatch(/^Oi! .*\(Aspirador\)/);
});

it("na agenda, o lembrete passado fica em hoje e o arquivo não diz quem deve", () => {
  const { overdue, upcoming } = buildAgenda(
    {
      darfs: [],
      invoices: [],
      events: [],
      announced: [],
      receivables: [
        { id: "1", who: "Bia", remind_on: "2026-12-01", amount: "50.00", currency: "BRL" },
      ],
    },
    TODAY,
    60,
  );
  expect(overdue).toEqual([]);
  expect(upcoming[0]).toMatchObject({ title: "Cobrar Bia", date: TODAY });
  expect(isIncoming(upcoming[0])).toBe(true);
  const file = toIcs(upcoming, {
    stamp: "2026-12-26T10:00:00Z",
    withValues: false,
    format: () => "",
  });
  expect(file).toContain("SUMMARY:Cobrar dinheiro a receber\r\n");
  expect(file).not.toContain("Bia");
});

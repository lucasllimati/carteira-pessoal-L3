import { expect, it } from "vitest";

import type { PurchaseReason, Warranty } from "./api";
import { reminders, warrantyEnd } from "./reminders";

const TODAY = "2026-12-26";
const warranty = (name: string, ends_on: string) => ({ id: name, name, ends_on }) as Warranty;
const reason = (ticker: string, reread_on: string, patch: Partial<PurchaseReason> = {}) =>
  ({ id: ticker, ticker, reread_on, action: "buy", state: "done", ...patch }) as PurchaseReason;

it("diz quando a garantia acaba e só apressa no último mês", () => {
  expect(warrantyEnd("2026-12-26", TODAY)).toEqual({ text: "acaba hoje", soon: true, past: false });
  expect(warrantyEnd("2026-12-27", TODAY).text).toBe("acaba amanhã");
  expect(warrantyEnd("2027-01-25", TODAY)).toMatchObject({ text: "acaba em 30 dias", soon: true });
  expect(warrantyEnd("2027-01-26", TODAY)).toMatchObject({
    text: "vale até 26/01/2027",
    soon: false,
  });
  expect(warrantyEnd("2026-12-25", TODAY)).toMatchObject({ soon: false, past: true });
});

it("lembra só do que está na hora", () => {
  const found = reminders(
    [reason("ITSA4", TODAY), reason("BBAS3", "2027-03-01")],
    [warranty("Geladeira", "2027-01-05"), warranty("Fogão", "2028-01-05")],
    TODAY,
  );
  expect(found.map((r) => r.text)).toEqual([
    "A garantia de Geladeira acaba em 10 dias",
    "Hora de reler por que você comprou ITSA4",
  ]);
});

it("no fim da espera pergunta se ainda quer; venda pede para rever a decisão", () => {
  const found = reminders(
    [
      reason("WEGE3", TODAY, { state: "waiting", action: "buy" }),
      reason("PETR4", TODAY, { action: "sell" }),
    ],
    [],
    TODAY,
  );
  expect(found.map((r) => r.text)).toEqual([
    "A espera acabou: ainda quer comprar WEGE3?",
    "Hora de rever a sua decisão sobre PETR4",
  ]);
  expect(found[0].href).toBe("/decisoes");
});

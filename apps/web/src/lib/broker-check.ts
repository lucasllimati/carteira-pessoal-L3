/** Esperado × o que caiu na corretora (ADR 0058): o extrato ao lado de Proventos. */
import type { BrokerCredits, IncomeKind } from "./api";
import { subtractMoney, sumMoney } from "./decimal";

export type CheckStatus = "ok" | "different" | "estimated" | "missing" | "absent";

export type CheckRow = {
  key: string;
  /** O lançamento do extrato; null = não caiu. */
  id: string | null;
  ticker: string;
  kind: IncomeKind;
  reimbursement: boolean;
  day: string;
  expected: string | null;
  fell: string | null;
  status: CheckStatus;
};

export const STATUS_LABEL: Record<CheckStatus, string> = {
  ok: "Bateu",
  different: "Valor diferente",
  estimated: "Era estimado",
  missing: "Falta em Proventos",
  absent: "Não caiu",
};

/** Do mais novo para o mais antigo, o que caiu e o que era esperado e não caiu. */
export function checkRows(data: BrokerCredits): CheckRow[] {
  const fell = data.credits.map((c): CheckRow => ({
    key: c.transaction_id,
    id: c.transaction_id,
    ticker: c.ticker,
    kind: c.kind,
    reimbursement: c.reimbursement,
    day: c.paid_on,
    expected: c.recorded,
    fell: c.amount,
    status: c.status === "registered" ? "ok" : c.status,
  }));
  const absent = data.absent.map((a, index): CheckRow => ({
    key: `absent-${index}`,
    id: null,
    ticker: a.ticker,
    kind: a.kind,
    reimbursement: a.reimbursement,
    day: a.pay_date,
    expected: a.amount,
    fell: null,
    status: "absent",
  }));
  return [...fell, ...absent].sort(
    (a, b) => b.day.localeCompare(a.day) || a.ticker.localeCompare(b.ticker),
  );
}

/** Do mais novo para o mais antigo (AAAA-MM). */
export const checkMonths = (rows: CheckRow[]) => [...new Set(rows.map((r) => r.day.slice(0, 7)))];

/** O que dá para pôr em Proventos com um OK. */
export const toRegister = (rows: CheckRow[]) =>
  rows.flatMap((r) =>
    r.id !== null && (r.status === "missing" || r.status === "estimated") ? [r.id] : [],
  );

export const differenceOf = (row: CheckRow) =>
  subtractMoney(row.fell ?? "0.00", row.expected ?? "0.00");

export function checkTotals(rows: CheckRow[]) {
  const expected = sumMoney(rows.map((r) => r.expected ?? "0.00"));
  const fell = sumMoney(rows.map((r) => r.fell ?? "0.00"));
  return { expected, fell, difference: subtractMoney(fell, expected) };
}

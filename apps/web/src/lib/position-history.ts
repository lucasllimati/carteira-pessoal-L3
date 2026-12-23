import type { AssetHistoryRow } from "./api";

/**
 * Quantidade de um ativo ao longo do tempo, mês a mês, a partir do histórico que a API já
 * entrega (`getAssetHistory`): o que tinha no começo do mês, quanto comprou, quanto vendeu,
 * o que veio de evento (desdobramento, bonificação, subscrição, grupamento) e com quanto
 * ficou. A posição de cada passo (`held`) vem pronta da API; aqui só se subtrai uma da
 * outra, em inteiros escalados (`BigInt`), sem `number`: as quantidades têm até 10 casas.
 * Provento não entra: a posição dele é a da data com, não a de depois do pagamento.
 * Day trade casado (compra e venda do mesmo dia) não muda a posição, então não conta como
 * movimento do mês: só a sobra que fica na carteira aparece em "comprou" ou "vendeu".
 */
export type QuantityMonth = {
  /** AAAA-MM */
  month: string;
  start: string;
  bought: string;
  sold: string;
  /** Líquido dos eventos do mês (com sinal: grupamento tira cotas). */
  events: string;
  end: string;
  /** A quantidade mudou no mês (compra, venda ou evento com efeito). */
  moved: boolean;
};

export type QuantityHistory = {
  /** Contínuo: do primeiro mês com movimento até o mês atual, sem pular mês parado. */
  months: QuantityMonth[];
  current: string;
  bought: string;
  sold: string;
  /** A maior quantidade que a carteira teve (o primeiro mês em que apareceu, mesmo no meio dele). */
  peak: { quantity: string; month: string };
};

export type QuantityPeriod = "12m" | "5y" | "all";
export const QUANTITY_PERIODS: { value: QuantityPeriod; label: string; months: number | null }[] = [
  { value: "12m", label: "12 meses", months: 12 },
  { value: "5y", label: "5 anos", months: 60 },
  { value: "all", label: "Tudo", months: null },
];

const PLACES = 10;
const NUMBER = /^(-?)(\d+)(?:\.(\d+))?$/;
// Sem literais BigInt (como 0n): o alvo do TypeScript do projeto é anterior ao ES2020.
const ZERO = BigInt(0);
const SCALE = BigInt(10) ** BigInt(PLACES);

function toUnits(value: string): bigint {
  const match = NUMBER.exec(value.trim());
  if (!match) throw new Error(`Quantidade inválida: ${value}`);
  const [, sign, whole, fraction = ""] = match;
  const units = BigInt(whole) * SCALE + BigInt(fraction.slice(0, PLACES).padEnd(PLACES, "0"));
  return sign === "-" ? -units : units;
}

/** Inteiro escalado → decimal sem zeros à direita ("150", "0.75", "-198"). */
function fromUnits(units: bigint): string {
  const negative = units < ZERO;
  const absolute = negative ? -units : units;
  const whole = (absolute / SCALE).toString();
  const fraction = (absolute % SCALE).toString().padStart(PLACES, "0").replace(/0+$/, "");
  return `${negative ? "-" : ""}${whole}${fraction ? `.${fraction}` : ""}`;
}

const monthOf = (day: string) => day.slice(0, 7);

function nextMonth(month: string): string {
  const [year, number] = month.split("-").map(Number);
  return number === 12 ? `${year + 1}-01` : `${year}-${String(number + 1).padStart(2, "0")}`;
}

export function quantityHistory(
  rows: AssetHistoryRow[],
  currentMonth: string,
): QuantityHistory | null {
  // `sort` é estável: no mesmo dia vale a ordem da API (a do ledger).
  const steps = rows
    .filter((row) => row.kind !== "income")
    .sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : 0));
  const first = steps[0];
  const last = steps[steps.length - 1];
  if (!first || !last) return null;

  type Sums = { bought: bigint; sold: bigint; events: bigint; end: bigint; moved: boolean };
  const byMonth = new Map<string, Sums>();
  let held = ZERO;
  // O pico é medido a cada passo, não só ao fim do mês: comprar e vender tudo no mesmo mês
  // também tem um pico.
  let peak = { units: ZERO, month: monthOf(first.day) };
  for (const step of steps) {
    const after = toUnits(step.held);
    const delta = after - held;
    held = after;
    const month = monthOf(step.day);
    const sums = byMonth.get(month) ?? {
      bought: ZERO,
      sold: ZERO,
      events: ZERO,
      end: ZERO,
      moved: false,
    };
    if (step.kind === "buy") sums.bought += delta;
    else if (step.kind === "sell") sums.sold -= delta;
    else sums.events += delta;
    if (delta !== ZERO) sums.moved = true;
    sums.end = after;
    byMonth.set(month, sums);
    if (after > peak.units) peak = { units: after, month };
  }

  const lastMonth = monthOf(last.day);
  const finalMonth = currentMonth > lastMonth ? currentMonth : lastMonth;
  const months: QuantityMonth[] = [];
  let carried = ZERO;
  let bought = ZERO;
  let sold = ZERO;
  for (let month = monthOf(first.day); month <= finalMonth; month = nextMonth(month)) {
    const sums = byMonth.get(month);
    const end = sums?.end ?? carried;
    months.push({
      month,
      start: fromUnits(carried),
      bought: fromUnits(sums?.bought ?? ZERO),
      sold: fromUnits(sums?.sold ?? ZERO),
      events: fromUnits(sums?.events ?? ZERO),
      end: fromUnits(end),
      moved: sums?.moved ?? false,
    });
    bought += sums?.bought ?? ZERO;
    sold += sums?.sold ?? ZERO;
    carried = end;
  }
  return {
    months,
    current: fromUnits(carried),
    bought: fromUnits(bought),
    sold: fromUnits(sold),
    peak: { quantity: fromUnits(peak.units), month: peak.month },
  };
}

/** O menor período que mostra todo o histórico (ativo vendido há anos não abre vazio). */
export function defaultPeriod(monthCount: number): QuantityPeriod {
  if (monthCount <= 12) return "12m";
  return monthCount <= 60 ? "5y" : "all";
}

export function inPeriod(months: QuantityMonth[], period: QuantityPeriod): QuantityMonth[] {
  const count = QUANTITY_PERIODS.find((option) => option.value === period)?.months ?? null;
  return count === null ? months : months.slice(-count);
}

import type {
  DatedChoice,
  IncomeCheck,
  IncomeCheckItem,
  IncomeDateChange,
  IncomeHistoryResult,
  IncomePeriod,
} from "./api";

export type PeriodKey = "recent" | "last" | "this" | "12" | "24" | "60" | "240" | "dates";
export const CHECK_PERIODS: [key: PeriodKey, label: string][] = [
  ["recent", "Mês passado e este"],
  ["last", "Só o mês passado"],
  ["this", "Só este mês"],
  ["12", "Últimos 12 meses"],
  ["24", "Últimos 2 anos"],
  ["60", "Últimos 5 anos"],
  ["240", "Desde a primeira compra"],
  ["dates", "Escolher as datas"],
];

/** O período escolhido, como a API entende; `null` com as datas faltando ou trocadas. */
export function periodOf(
  key: PeriodKey,
  today: string,
  dates: { start: string; end: string },
): IncomePeriod | null {
  if (key === "recent") return { months: 2 };
  if (key === "this") return { months: 1 };
  if (key === "last") {
    const [year, month] = today.split("-").map(Number);
    const day = (d: Date) => d.toISOString().slice(0, 10);
    return {
      months: 1,
      start: day(new Date(Date.UTC(year, month - 2, 1))),
      end: day(new Date(Date.UTC(year, month - 1, 0))),
    };
  }
  if (key !== "dates") return { months: Number(key) };
  const { start, end } = dates;
  return start && end && start <= end && start <= today ? { months: 1, start, end } : null;
}

/** Os que o app consegue lançar: o Yahoo tem, a carteira não, e há valor calculado. */
export const missingItems = (items: IncomeCheckItem[]) =>
  items.filter((item) => item.status === "missing" && item.expected !== null);

/** Os rendimentos de FII lançados à mão com total fixo que podem passar a ser por cota. */
export const fixableItems = (items: IncomeCheckItem[]) =>
  items.filter((item) => item.fix_id !== null);

/** O teto da API por pedido (o resto aparece de novo na busca seguinte). */
const MAX_CHOSEN = 1000;

/** A chave de uma proposta de data com na lista (o primeiro lançamento do pagamento). */
export const dateKey = (change: IncomeDateChange) => change.ids[0] ?? "";

/**
 * Os lançamentos das propostas que a pessoa não desmarcou, cada um com a data com que ela
 * viu. Um pagamento entra inteiro ou fica de fora (o servidor só aceita o pagamento inteiro),
 * até o teto da API por pedido.
 */
export function chosenDates(changes: IncomeDateChange[], left: ReadonlySet<string>): DatedChoice[] {
  const chosen: DatedChoice[] = [];
  for (const change of changes) {
    if (left.has(dateKey(change))) continue;
    if (chosen.length + change.ids.length > MAX_CHOSEN) break;
    chosen.push(...change.ids.map((id) => ({ id, com_date: change.com_date })));
  }
  return chosen;
}

const plural = (n: number, one: string, many: string) => (n === 1 ? `1 ${one}` : `${n} ${many}`);

/** O que foi gravado, em frases curtas (sem valores: funciona com eles ocultos). */
export function historyMessage(result: IncomeHistoryResult): string {
  const parts: string[] = [];
  if (result.created > 0) {
    parts.push(
      `${plural(result.created, "provento estimado lançado", "proventos estimados lançados")}.`,
    );
  }
  if (result.corrected > 0) {
    parts.push(
      `${plural(result.corrected, "provento passou", "proventos passaram")} a ser por cota.`,
    );
  }
  if (result.dated > 0) {
    parts.push(
      `${plural(result.dated, "provento ganhou", "proventos ganharam")} a data com. Valor e pagamento não mudaram.`,
    );
  }
  if (result.removed > 0) {
    parts.push(
      `${plural(result.removed, "estimado antigo saiu", "estimados antigos saíram")}: não batia com o histórico ou com a posição.`,
    );
  }
  if (parts.length === 0) {
    parts.push("Nada novo para gravar. Os estimados que você excluiu não voltam.");
  }
  return parts.join(" ");
}

export const CHECK_STATUS_LABEL: Record<IncomeCheckItem["status"], string> = {
  missing: "Faltando",
  extra: "Sobrando",
  different: "Valor diferente",
};

/** Frase do resumo da conferência (sem valores: funciona com os valores ocultos). */
export function checkSummary(result: IncomeCheck): string {
  const count = result.items.length;
  const checked = result.checked.length;
  if (checked === 0 && result.failed.length === 0) {
    return "Nenhum ativo para conferir nesta carteira.";
  }
  const found =
    count === 0
      ? "Nenhuma diferença encontrada"
      : `${count} ${count === 1 ? "diferença para revisar" : "diferenças para revisar"}`;
  const assets = `${checked} ${checked === 1 ? "ativo conferido" : "ativos conferidos"}`;
  const dates =
    result.dates.length > 0
      ? ` ${plural(result.dates.length, "data com para completar", "datas com para completar")}.`
      : "";
  const failed =
    result.failed.length > 0
      ? ` O Yahoo não respondeu para ${result.failed.join(", ")}: tente de novo mais tarde.`
      : "";
  const skipped =
    result.skipped.length > 0
      ? ` Ficaram de fora (limite de ativos): ${result.skipped.length}.`
      : "";
  return `${found} (${assets}).${dates}${failed}${skipped}`;
}

/**
 * Estimado sem o dia do pagamento: a fonte só deu a data-ex, que é o dia útil depois da data
 * com (`ex_date` na API), e o pagamento ficou nela.
 */
export function paidOnExDate(event: { pay_date: string; ex_date: string | null }): boolean {
  if (event.ex_date === null) return false;
  const day = new Date(`${event.ex_date}T00:00:00Z`);
  const friday = day.getUTCDay() === 5;
  day.setUTCDate(day.getUTCDate() + (friday ? 3 : 1));
  return event.pay_date <= day.toISOString().slice(0, 10);
}

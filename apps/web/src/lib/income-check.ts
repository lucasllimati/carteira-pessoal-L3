import type { IncomeCheck, IncomeCheckItem, IncomeHistoryResult } from "./api";

/** O teto da API: 20 anos, ou seja, desde a primeira compra. */
export const WHOLE_HISTORY = 240;
export const CHECK_PERIODS: [months: number, label: string][] = [
  [WHOLE_HISTORY, "Desde a primeira compra"],
  [60, "Últimos 5 anos"],
  [24, "Últimos 2 anos"],
  [12, "Últimos 12 meses"],
];

/** Os que o app consegue lançar: o Yahoo tem, a carteira não, e há valor calculado. */
export const missingItems = (items: IncomeCheckItem[]) =>
  items.filter((item) => item.status === "missing" && item.expected !== null);

/** Os rendimentos de FII lançados à mão com total fixo que podem passar a ser por cota. */
export const fixableItems = (items: IncomeCheckItem[]) =>
  items.filter((item) => item.fix_id !== null);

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
  const failed =
    result.failed.length > 0
      ? ` O Yahoo não respondeu para ${result.failed.join(", ")}: tente de novo mais tarde.`
      : "";
  const skipped =
    result.skipped.length > 0
      ? ` Ficaram de fora (limite de ativos): ${result.skipped.length}.`
      : "";
  return `${found} (${assets}).${failed}${skipped}`;
}

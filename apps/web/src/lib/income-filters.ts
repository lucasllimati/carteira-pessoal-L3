/**
 * Filtros da análise de proventos: períodos prontos e a consulta para a API.
 * As contas (totais, médias, participação) ficam na API, em Decimal.
 */

import { CLASS_LABEL } from "./classes";

export type PeriodPreset = "12m" | "year" | "last_year" | "all";

/**
 * Como dividir cada mês do gráfico. `origin` separa o rendimento normal do de subscrição e
 * `code` mostra cada código (KNRI11, KNRI12, KNRI13).
 */
export type IncomeSplit = "class" | "kind" | "sector" | "origin" | "code";

export type IncomeFilterState = {
  start: string; // AAAA-MM
  end: string; // AAAA-MM
  kinds: string[];
  classes: string[];
  tickers: string[];
  /** Setor do cadastro (num FII, o tipo); texto vazio = sem setor. */
  sectors: string[];
  /** Códigos como vieram (só KNRI13), antes de juntar o recibo com o principal. */
  codes: string[];
  split: IncomeSplit | null;
};

function monthKey(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

/** Período pronto em meses (AAAA-MM), no calendário do navegador. */
export function periodRange(
  preset: PeriodPreset,
  today: Date,
  firstIncome: string | null = null,
): { start: string; end: string } {
  const year = today.getFullYear();
  const month = today.getMonth() + 1;
  const end = monthKey(year, month);
  const twelve = month === 12 ? monthKey(year, 1) : monthKey(year - 1, month + 1);
  switch (preset) {
    case "year":
      return { start: monthKey(year, 1), end };
    case "last_year":
      return { start: monthKey(year - 1, 1), end: monthKey(year - 1, 12) };
    case "all":
      return { start: firstIncome ? firstIncome.slice(0, 7) : twelve, end };
    default:
      return { start: twelve, end };
  }
}

/** Consulta de `GET /income/analysis`: cada valor repete a chave; vazio não filtra. */
export function analysisQuery(filters: IncomeFilterState): string {
  const params = new URLSearchParams({ start: filters.start, end: filters.end });
  for (const value of [...filters.kinds].sort()) params.append("kind", value);
  for (const value of [...filters.classes].sort()) {
    // A classe criada pela pessoa vai pelo id; a fixa, pelo nome.
    params.append(value in CLASS_LABEL ? "asset_class" : "custom_class", value);
  }
  for (const value of [...filters.tickers].sort()) params.append("ticker", value);
  for (const value of [...filters.sectors].sort()) params.append("sector", value);
  for (const value of [...filters.codes].sort()) params.append("code", value);
  if (filters.split) params.set("split", filters.split);
  return params.toString();
}

/** Liga ou desliga um valor de um filtro de várias escolhas. */
export function toggle(values: string[], value: string): string[] {
  return values.includes(value) ? values.filter((item) => item !== value) : [...values, value];
}

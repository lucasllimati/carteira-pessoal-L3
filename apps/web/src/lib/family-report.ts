/** Relatório do mês para a família (ADR 0047): escolhe e compara o que a API manda. */
import type { FamilyReport } from "./api";
import { percentOf, subtractMoney, toCents } from "./decimal";
import { monthResult } from "./finance";
import { type Mean, meanOf, moreOrLess } from "./month-average";
import { count } from "./plural";

/** Quanto o patrimônio mudou desde o mês anterior; nulo sem os dois. */
export function worthChange({ worth, previous }: FamilyReport): string | null {
  return worth && previous ? subtractMoney(worth.total, previous.total) : null;
}

/**
 * O número que mede cada meta, ou nulo quando ele enganaria: patrimônio sem as contas ou com
 * dólar de fora pareceria mais longe da meta do que está.
 */
export function goalCurrent(kind: "net_worth" | "passive_income", report: FamilyReport) {
  if (report.has_dollars) return null;
  if (kind === "passive_income") return report.monthly_income;
  return report.worth && report.worth.accounts !== null ? report.worth.total : null;
}

/** Quanto o patrimônio mudou desde o primeiro mês da evolução; nulo com menos de três meses. */
export function longChange({ history, worth }: FamilyReport) {
  const from = history.findIndex((point) => point.worth !== null);
  const months = history.length - 1 - from;
  const first = from < 0 ? null : history[from].worth;
  if (!worth || first === null || months < 3) return null;
  return { change: subtractMoney(worth.total, first), months };
}

/** Média dos proventos nos meses anteriores ao do relatório, desde que havia patrimônio. */
export const incomeMean = ({ history }: FamilyReport): Mean | null =>
  meanOf(
    history
      .slice(0, -1)
      .filter((point) => point.worth !== null)
      .map((point) => point.income),
  );

/** Média dos gastos nos meses anteriores com movimento. */
export const spentMean = ({ history }: FamilyReport): Mean | null =>
  meanOf(
    history
      .slice(0, -1)
      .filter((p) => p.spent !== null && p.earned !== null && moved(p.spent, p.earned))
      .map((p) => p.spent as string),
  );

const moved = (...values: string[]) => values.some((value) => toCents(value) !== BigInt(0));

/** O mês em frases, para ler em voz alta. Só diz o que os números sustentam. */
export function reportSentences(
  report: FamilyReport,
  running: boolean,
  money: (value: string) => string,
): string[] {
  const out: string[] = [];
  const change = worthChange(report);
  const year = longChange(report);
  if (change !== null && !running) {
    const told = moreOrLess(change, money);
    const since = year && moreOrLess(year.change, money);
    out.push(
      `${told ? `O patrimônio fechou o mês com ${told}` : "O patrimônio ficou igual no mês"}${
        since && year ? `. Em ${count(year.months, "mês", "meses")}, foram ${since}` : ""
      }.`,
    );
  }
  const income = report.income.find((item) => item.currency === "BRL")?.amount ?? "0.00";
  const usual = incomeMean(report);
  if (moved(income)) {
    const told = usual && !running ? moreOrLess(subtractMoney(income, usual.value), money) : null;
    out.push(
      `Os proventos somaram ${money(income)}${
        told && usual ? `, ${told} do que a média dos ${usual.months} meses anteriores` : ""
      }.`,
    );
  }
  const result = report.finance && monthResult(report.finance.flows, report.month, "BRL");
  if (result && moved(result.income, result.expense)) {
    const short = result.net.startsWith("-");
    const rate =
      moved(result.net) && !short && !running && moved(result.income)
        ? percentOf(result.net, result.income)
        : null;
    out.push(
      `Entrou ${money(result.income)} e saiu ${money(result.expense)}: ${
        short ? `faltou ${money(result.net.slice(1))}` : `sobrou ${money(result.net)}`
      }${rate ? ` (${rate.replace(".", ",")}% do que entrou)` : ""}.`,
    );
    const mean = spentMean(report);
    const told = mean && !running && moreOrLess(subtractMoney(result.expense, mean.value), money);
    if (told && mean)
      out.push(`Os gastos foram ${told} do que a média dos ${mean.months} meses anteriores.`);
  }
  return out;
}

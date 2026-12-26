/** Avisos dos fundos imobiliários: o que mudou e merece um olhar, nunca comprar ou vender. */
import type { FundAverage, FundReport, FundReports, IncomeCut } from "./api";
import { formatPercent, formatShare, toChartNumber } from "./format";
import { reportMonth } from "./fund-report";

/** Os cortes são nossos: abaixo deles a mudança é comum e o aviso viraria barulho. */
export const VACANCY_POINTS = 5;
export const BOOK_DROP_PCT = 5;

export type FundAlertKind = "income" | "vacancy" | "book" | "late";
export type FundAlert = { ticker: string; kind: FundAlertKind; title: string; detail: string };

const ORDER: FundAlertKind[] = ["income", "vacancy", "book", "late"];

/** Fundo de cota barata paga centavos: com duas casas, R$ 0,095 pareceria R$ 0,10. */
const perShare = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  maximumFractionDigits: 4,
});

const cutAlert = (cut: IncomeCut): FundAlert => ({
  ticker: cut.ticker,
  kind: "income",
  title: "Rendimento menor",
  detail: `Pagou ${perShare.format(toChartNumber(cut.paid))} por cota em ${reportMonth(`${cut.month}-01`)}; o de costume era ${perShare.format(toChartNumber(cut.usual))} (${formatPercent(cut.pct)}).`,
});

function vacancyAlert(report: FundReport): FundAlert | null {
  const { vacancy: now, vacancy_before: before } = report;
  // Número declarado que parece a ocupação não serve para comparar, em nenhum dos dois.
  if (!now || !before || now.doubtful || before.doubtful) return null;
  if (toChartNumber(now.percent) - toChartNumber(before.percent) < VACANCY_POINTS) return null;
  return {
    ticker: report.ticker,
    kind: "vacancy",
    title: "Mais área vaga",
    detail: `A vacância foi de ${formatShare(before.percent)} para ${formatShare(now.percent)} no trimestre até ${reportMonth(now.reference)}.`,
  };
}

function bookAlert(item: FundAverage): FundAlert | null {
  const change = item.book_change_12m;
  if (change === null || toChartNumber(change) > -BOOK_DROP_PCT) return null;
  return {
    ticker: item.ticker,
    kind: "book",
    title: "Patrimônio menor",
    detail: `O valor patrimonial da cota mudou ${formatPercent(change)} em 12 meses, sem contar os rendimentos pagos.`,
  };
}

function lateAlert(report: FundReport, usual: string | null): FundAlert | null {
  if (usual === null || report.reference >= usual) return null;
  return {
    ticker: report.ticker,
    kind: "late",
    title: "Informe atrasado",
    detail: `O último informe é de ${reportMonth(report.reference)}; a maioria dos fundos já entregou o de ${reportMonth(usual)}.`,
  };
}

/** Primeiro o que mexe na renda; no mesmo assunto, pelo código. Só fundos da carteira. */
export function fundAlerts(
  tickers: string[],
  reports: FundReports | null,
  averages: FundAverage[],
  cuts: IncomeCut[],
): FundAlert[] {
  const held = new Set(tickers);
  const items = reports?.items ?? [];
  const found = [
    ...cuts.map(cutAlert),
    ...items.map(vacancyAlert),
    ...averages.map(bookAlert),
    ...items.map((item) => lateAlert(item, reports?.usual_month ?? null)),
  ].filter((alert): alert is FundAlert => alert !== null && held.has(alert.ticker));
  return found.sort(
    (a, b) =>
      ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind) || a.ticker.localeCompare(b.ticker, "pt-BR"),
  );
}

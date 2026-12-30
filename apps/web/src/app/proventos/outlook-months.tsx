import { KIND_LABEL } from "@/components/income-form";
import type { IncomeAnnounced, IncomeEventItem, IncomeOutlookMonth } from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { type CurrencyCode, formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { basisText, certainOf, NOTHING, projectedPart } from "@/lib/income-projection";
import { count } from "@/lib/plural";

import { EventualTag } from "./eventual-tag";

/** O que mostrar do que vem pela frente. */
export type OutlookView = "all" | "sure" | "guess";
type Line = { key: string; ticker: string; note: string | null; amount: string };

/**
 * Mês a mês, o que já é certo e o que é só projeção, com os ativos de cada parte. O certo vem
 * com o dia do pagamento; a projeção não tem dia, e diz de onde saiu.
 */
export function OutlookMonths({
  current,
  months,
  events,
  announced,
  view,
  currency,
  hidden,
}: {
  /** O que falta cair no mês em curso. */
  current: readonly IncomeOutlookMonth[];
  months: readonly IncomeOutlookMonth[];
  /** Só os que ainda vão ser pagos. */
  events: readonly IncomeEventItem[];
  announced: readonly IncomeAnnounced[];
  view: OutlookView;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const rows = [...current, ...months].flatMap((month) => {
    const sure = certainOf(month);
    const guess = projectedPart(month, "normal");
    const total = view === "all" ? month.expected : view === "sure" ? sure : guess;
    return total === NOTHING ? [] : [{ month, sure, guess, total }];
  });
  if (rows.length === 0) {
    return (
      <p className="text-muted text-sm">
        {view === "sure"
          ? "Nenhum pagamento confirmado ou anunciado por enquanto."
          : "Nada projetado: o que vem pela frente já está confirmado."}
      </p>
    );
  }
  return (
    <div className="divide-line divide-y">
      {rows.map(({ month, sure, guess, total }) => (
        <details key={month.month} className="group">
          <summary className="focus-visible:outline-brand flex min-h-12 cursor-pointer items-center gap-3 py-2 text-sm focus-visible:outline-2">
            <span className="min-w-0 flex-1">
              <span className="font-semibold">{formatMonthLong(month.month)}</span>
              {current.includes(month) && <span className="text-muted"> (o que falta)</span>}
              {view === "all" && (
                <span className="text-muted block text-xs tabular-nums">
                  {[
                    sure !== NOTHING && `confirmado ${money(sure)}`,
                    guess !== NOTHING && `projeção ${money(guess)}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              )}
            </span>
            <span className="font-semibold tabular-nums">{money(total)}</span>
          </summary>
          <div className="grid gap-4 pb-4 pl-5 @2xl:grid-cols-2">
            {view !== "guess" && sure !== NOTHING && (
              <Lines
                title="Confirmado"
                total={money(sure)}
                money={money}
                lines={sureLines(month, sure, events, announced)}
              />
            )}
            {view !== "sure" && guess !== NOTHING && (
              <Lines
                title="Projeção"
                total={money(guess)}
                money={money}
                lines={guessLines(month)}
              />
            )}
            {view !== "sure" &&
              month.assets
                .filter((asset) => asset.eventual !== NOTHING)
                .map((asset) => (
                  <p key={asset.ticker} className="text-muted text-xs">
                    <EventualTag /> {asset.ticker}, {money(asset.eventual)}: fora da soma.
                  </p>
                ))}
          </div>
        </details>
      ))}
    </div>
  );
}

function Lines({
  title,
  total,
  lines,
  money,
}: {
  title: string;
  total: string;
  lines: Line[];
  money: (value: string) => string;
}) {
  return (
    <section className="text-sm">
      <h4 className="border-line flex justify-between gap-3 border-b pb-1 font-semibold">
        <span>
          {title}
          <span className="text-muted font-normal"> · {count(lines.length, "linha")}</span>
        </span>
        <span className="tabular-nums">{total}</span>
      </h4>
      <ul>
        {lines.map((line) => (
          <li key={line.key} className="flex justify-between gap-3 py-1.5">
            <span className="min-w-0">
              <span className="font-medium">{line.ticker}</span>
              {line.note && <span className="text-muted block text-xs">{line.note}</span>}
            </span>
            <span className="tabular-nums">{money(line.amount)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Cada pagamento certo do mês, com o dia. Se não fechar com o total, vai por ativo, sem dia. */
export function sureLines(
  month: IncomeOutlookMonth,
  total: string,
  events: readonly IncomeEventItem[],
  announced: readonly IncomeAnnounced[],
): Line[] {
  const here = (day: string) => day.startsWith(month.month);
  const paid = [
    ...events
      .filter((e) => here(e.pay_date))
      .map((e) => ({
        key: e.id,
        day: e.pay_date,
        ticker: e.ticker,
        note: `${formatDate(e.pay_date)}, ${KIND_LABEL[e.kind]}`,
        amount: e.amount,
      })),
    ...announced.flatMap((a, i) =>
      a.amount !== null && here(a.pay_date)
        ? [
            {
              key: `anunciado-${i}`,
              day: a.pay_date,
              ticker: a.ticker,
              note: `${formatDate(a.pay_date)}, ${KIND_LABEL[a.kind]}, anunciado: conta para quem tiver no fim de ${formatDate(a.com_date)}`,
              amount: a.amount,
            },
          ]
        : [],
    ),
  ].sort((a, b) => a.day.localeCompare(b.day) || a.ticker.localeCompare(b.ticker));
  if (sumMoney(paid.map((p) => p.amount)) === total) return paid;
  return month.assets
    .filter((asset) => certainOf(asset) !== NOTHING)
    .map((asset) => ({
      key: asset.ticker,
      ticker: asset.ticker,
      note: null,
      amount: certainOf(asset),
    }));
}

const guessLines = (month: IncomeOutlookMonth): Line[] =>
  month.assets
    .map((asset) => ({
      key: asset.ticker,
      ticker: asset.ticker,
      note: basisText(month.month, asset, "normal"),
      amount: projectedPart(asset, "normal"),
    }))
    .filter((line) => line.amount !== NOTHING);

import type { HoldingGrowth, RealPoint } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import type { TreasuryBond } from "@/lib/fixed-income";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatPercent,
  toChartNumber,
} from "@/lib/format";

import { CurveChart, type CurveChartPoint } from "./charts/curve-chart";

const NAMES = {
  curve: "Projetado",
  real: "Valor real",
  gap: "Diferença",
  market: "Preço do Tesouro",
};
const COUPON: readonly TreasuryBond[] = ["prefixado_juros", "ipca_juros", "igpm_juros"];

/** Real × projetado: a curva da taxa combinada desde a aplicação e os saldos informados. */
export function HoldingGrowthChart({
  growth,
  currency,
  hidden,
  bond,
}: {
  growth: HoldingGrowth;
  currency: CurrencyCode;
  hidden: boolean;
  bond?: TreasuryBond | null;
}) {
  const last = growth.reals.at(-1);
  return (
    <section
      aria-labelledby="real-projetado"
      className="bg-mist flex flex-col gap-3 rounded-2xl p-4"
    >
      <div>
        <h3 id="real-projetado" className="font-semibold">
          Real × projetado
        </h3>
        <p className="text-muted text-xs">
          Quanto valeria desde a aplicação, só pela taxa cadastrada. Estimativa bruta, antes do IR.
        </p>
      </div>
      <CurveChart
        points={chartPoints(growth, currency, hidden)}
        today={growth.today}
        ariaLabel="Valor projetado pela taxa e valores reais, desde a aplicação"
        names={NAMES}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
      />
      {last ? (
        <Comparison last={last} currency={currency} hidden={hidden} />
      ) : (
        <p className="text-sm">Use &quot;Atualizar saldo&quot; para comparar com o valor real.</p>
      )}
      <ul className="text-muted flex list-disc flex-col gap-1 pl-4 text-xs">
        <li>
          Nos meses passados valem as taxas publicadas pelo Banco Central; onde faltam e daqui para
          a frente, a média recente. O futuro é só uma noção.
        </li>
        {last?.source === "balance" && (
          <li>Se o saldo informado já vem sem o imposto, é normal ficar abaixo da curva.</li>
        )}
        {growth.market.length > 0 && (
          <li>
            Preço do Tesouro: o valor de resgate no fim de cada mês, pela quantidade que você
            informou, desde a última compra ou resgate.
          </li>
        )}
        {bond && bond !== "selic" && (
          <li>
            Antes do vencimento, o preço deste título sobe e desce com os juros do mercado. A taxa
            combinada só vale para quem leva até o fim.
          </li>
        )}
        {bond && COUPON.includes(bond) && (
          <li>
            Este título paga juros a cada seis meses. A curva faz a conta como se eles ficassem
            aplicados, então fica acima do real.
          </li>
        )}
      </ul>
    </section>
  );
}

function Comparison({
  last,
  currency,
  hidden,
}: {
  last: RealPoint;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const what = last.source === "treasury" ? "o preço do Tesouro dava" : "o saldo informado era";
  if (last.projected === null || last.gap === null) {
    return (
      <p className="text-sm">
        Em {formatDate(last.day)}, {what} <strong>{money(last.value)}</strong>. Já passou do
        vencimento, então não há projeção para comparar.
      </p>
    );
  }
  const gap = toChartNumber(last.gap);
  const pct = last.gap_pct === null ? "" : ` (${formatPercent(last.gap_pct, hidden)})`;
  return (
    <p className="text-sm">
      Em {formatDate(last.day)}, {what} <strong>{money(last.value)}</strong>. Pela taxa, seriam{" "}
      <strong>{money(last.projected)}</strong>
      {hidden
        ? "."
        : gap === 0
          ? ": bateu."
          : `: ${money(last.gap.replace("-", ""))} ${gap > 0 ? "a mais" : "a menos"} que o projetado${pct}.`}
    </p>
  );
}

/** Junta a curva e os valores reais numa lista só, em ordem de data. */
export function chartPoints(
  growth: HoldingGrowth,
  currency: CurrencyCode,
  hidden: boolean,
): CurveChartPoint[] {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const text = (day: string) => ({
    key: day,
    label: formatMonth(day.slice(0, 7)),
    title: formatDate(day),
  });
  const projection = ({ projected }: RealPoint) => ({
    curve: projected === null ? null : toChartNumber(projected),
    curveText: projected === null ? "sem projeção" : money(projected),
  });
  // Onde há preços do Tesouro, só os dias deles: assim a dica traz sempre os dois valores.
  const [first, last] = [growth.market[0]?.day, growth.market.at(-1)?.day];
  const priced = (day: string) =>
    first !== undefined && last !== undefined && first < day && day < last;
  const byDay = new Map<string, CurveChartPoint>(
    growth.points
      .filter((point) => !priced(point.day))
      .map((point) => [
        point.day,
        { ...text(point.day), curve: toChartNumber(point.value), curveText: money(point.value) },
      ]),
  );
  for (const point of growth.market) {
    byDay.set(point.day, {
      ...text(point.day),
      ...projection(point),
      market: { value: toChartNumber(point.value), text: money(point.value) },
    });
  }
  for (const real of growth.reals) {
    byDay.set(real.day, {
      market: byDay.get(real.day)?.market,
      ...text(real.day),
      ...projection(real),
      real: {
        value: toChartNumber(real.value),
        text: money(real.value),
        gapText: real.gap === null ? "sem projeção" : money(real.gap),
      },
    });
  }
  return [...byDay.values()].sort((a, b) => a.key.localeCompare(b.key));
}

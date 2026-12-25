"use client";

import { useMemo, useState } from "react";

import { type Chance, chanceOf } from "@/lib/chance";
import { currentMonth, shiftMonth } from "@/lib/finance";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { duration } from "@/lib/planning";
import { saveFile } from "@/lib/save-file";
import {
  neededMonthly,
  type PlanPoint,
  reachedMonth,
  runPlan,
  scenariosCsv,
  yearRows,
} from "@/lib/scenario";
import { type Goal, type ScenarioKey, SCENARIOS, type SimulatorInput } from "@/lib/simulator-form";

import { IndexChart } from "./charts/index-chart";
import { BTN_LINK, CARD, CARD_TITLE, KPI_2 } from "./ui";

const brl = (value: string) => formatMoney(value, "BRL");
/** Estimativa estatística: arredondada aos milhares, para não parecer exata. */
const about = (value: number) => brl(`${Math.round(value / 1000) * 1000}.00`);

const COLOR: Record<ScenarioKey, string> = {
  low: "var(--cat-2)",
  base: "var(--cat-1)",
  high: "var(--cat-3)",
};
/** A faixa provável: 8 em cada 10 simulações ficam entre estas duas linhas. */
const RANGE: [string, string] = ["low", "high"];
/** Em prazos longos, um ponto por trimestre desenha a mesma curva. */
const DENSE_MONTHS = 240;

/** O resultado: a resposta em uma frase, os três cenários, o gráfico e a tabela por ano. */
export function SimulatorResults({ input, goal }: { input: SimulatorInput; goal: Goal }) {
  const [today, setToday] = useState(true);
  const [detail, setDetail] = useState<ScenarioKey>("base");
  const { plan, rates, target, volatility } = input;

  const scenarios = useMemo(
    () =>
      SCENARIOS.map(({ key, name }) => {
        const result = runPlan(plan, rates[key]);
        return {
          key,
          name,
          result,
          last: result.points[result.points.length - 1],
          reached: target === null ? null : reachedMonth(result, target),
        };
      }),
    [plan, rates, target],
  );
  const needed = useMemo(
    () => (target === null ? null : neededMonthly(plan, rates.base, target)),
    [plan, rates.base, target],
  );
  const chance = useMemo(
    () => (target === null ? null : chanceOf(plan, rates.base, volatility, target)),
    [plan, rates.base, volatility, target],
  );
  const pick = (point: PlanPoint) => (today ? point.real : point.net);
  const base = scenarios.find((s) => s.key === "base")!;
  const now = currentMonth();
  const years = plan.months / 12;
  const term = duration(plan.months);

  const months = base.result.points
    .map((p) => p.month)
    .filter((m) => plan.months <= DENSE_MONTHS || m % 3 === 0);
  const chosen = scenarios.find((s) => s.key === detail)!;

  return (
    <>
      <section aria-labelledby="simulador-resposta" className={CARD}>
        <h2 id="simulador-resposta" className={CARD_TITLE}>
          Resultado
        </h2>
        {target === null ? (
          <p role="status" className="text-loss text-sm">
            Com esse rendimento, depois do imposto e da inflação não sobra renda: viver dela
            consumiria o patrimônio. Aumente o rendimento ou reduza as taxas.
          </p>
        ) : (
          <div role="status" className="flex flex-col gap-1">
            <p className={KPI_2}>
              {base.reached === null
                ? `Em ${term} você não chega à meta`
                : base.reached === 0
                  ? "Você já tem o valor da meta"
                  : `Você chega em ${duration(base.reached)}`}
            </p>
            <p className="text-muted text-sm">
              {base.reached !== null && base.reached > 0 && (
                <>No cenário base, em {formatMonthLong(shiftMonth(now, base.reached))}. </>
              )}
              {goal === "income" && (
                <>Para essa renda sem gastar o principal, você precisa de {brl(target)} de hoje. </>
              )}
              {needed === null
                ? "Nenhum aporte razoável alcança a meta nesse prazo."
                : needed === "0.00"
                  ? `Em ${term} você chega mesmo sem aportar.`
                  : `Para chegar em ${term}, o aporte seria de ${brl(needed)} por mês.`}
            </p>
          </div>
        )}
        {chance && Number(volatility) > 0 && (
          <p className="bg-mist rounded-xl p-3 text-sm">
            Com o rendimento oscilando {volatility.replace(".", ",")}% ao ano, a chance de bater a
            meta em {term} é de cerca de <strong>{chance.pct}%</strong>. Em 8 de cada 10 simulações,
            você termina com algo entre {about(chance.low)} e {about(chance.high)} de hoje.
          </p>
        )}
        <ul className="grid gap-3 sm:grid-cols-3">
          {scenarios.map(({ key, name, last, reached, result }) => (
            <li key={key} className="border-line flex flex-col gap-2 rounded-xl border p-4">
              <p className="flex items-center gap-2 text-sm font-medium">
                <span
                  aria-hidden="true"
                  className="size-2.5 rounded-sm"
                  style={{ background: COLOR[key] }}
                />
                {name}
              </p>
              <p className="text-xl font-semibold tabular-nums">{brl(pick(last))}</p>
              <dl className="text-muted flex flex-col gap-1 text-xs">
                <Line
                  name="Meta"
                  value={
                    reached === null
                      ? "não chega"
                      : reached === 0
                        ? "já tem"
                        : `em ${duration(reached)}`
                  }
                />
                <Line name="Total que entrou" value={brl(last.contributed)} />
                {last.withdrawn !== "0.00" && (
                  <Line name="Total retirado" value={brl(last.withdrawn)} />
                )}
                {result.depletedAt !== null && (
                  <Line name="O dinheiro acaba" value={`em ${duration(result.depletedAt)}`} alert />
                )}
              </dl>
            </li>
          ))}
        </ul>
      </section>

      {chance && Number(volatility) > 0 && plan.months > 0 && (
        <ProbableRange years={chance.years} volatility={volatility} />
      )}

      <section aria-labelledby="simulador-evolucao" className={CARD}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="simulador-evolucao" className={CARD_TITLE}>
            Evolução em {years === 1 ? "1 ano" : `${years} anos`}
          </h2>
          <label className="flex min-h-11 items-center gap-2 text-sm sm:min-h-8">
            <input
              type="checkbox"
              checked={today}
              onChange={(e) => setToday(e.target.checked)}
              className="accent-brand size-4"
            />
            Em valores de hoje
          </label>
        </div>
        <p className="text-muted text-sm">
          Saldo já sem o imposto do resgate
          {today && Number(plan.inflationPct) > 0 ? " e sem a inflação do período" : ""}.
        </p>
        <IndexChart
          ariaLabel="Saldo projetado nos três cenários"
          baseline={0}
          formatTick={(value) => formatCompactMoney(value, "BRL")}
          dates={months.map((m) => `${shiftMonth(now, m)}-01`)}
          labels={months.map((m) => formatMonth(shiftMonth(now, m)))}
          titles={months.map((m) => formatMonthLong(shiftMonth(now, m)))}
          series={scenarios.map(({ key, name, result }) => ({
            key,
            name,
            color: COLOR[key],
            main: key === "base",
            values: months.map((m) => toChartNumber(pick(result.points[m]))),
            texts: months.map((m) => brl(pick(result.points[m]))),
          }))}
        />
        <details>
          <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center text-sm font-medium focus-visible:outline-2">
            Ver ano a ano
          </summary>
          <div className="flex flex-col gap-3 pt-1">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div role="group" aria-label="Cenário da tabela" className="flex gap-1">
                {SCENARIOS.map(({ key, name }) => (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={detail === key}
                    onClick={() => setDetail(key)}
                    className={`focus-visible:outline-brand min-h-11 rounded-lg px-3 text-sm font-medium focus-visible:outline-2 sm:min-h-8 ${detail === key ? "bg-mist" : "text-muted hover:bg-mist"}`}
                  >
                    {name}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() =>
                  saveFile({
                    blob: new Blob([scenariosCsv(scenarios)], { type: "text/csv;charset=utf-8" }),
                    fileName: "simulacao.csv",
                  })
                }
                className={BTN_LINK}
              >
                Baixar CSV
              </button>
            </div>
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Ano a ano">
              <table className="w-full min-w-[40rem] text-sm">
                <caption className="sr-only">Ano a ano no cenário {chosen.name}</caption>
                <thead className="text-muted text-xs">
                  <tr>
                    <th scope="col" className="py-2 text-left font-medium">
                      Ano
                    </th>
                    {[
                      "Entrou",
                      "Saiu",
                      "Rendeu",
                      "Saldo bruto",
                      "Saldo líquido",
                      "Em valores de hoje",
                    ].map((title) => (
                      <th key={title} scope="col" className="py-2 pl-3 text-right font-medium">
                        {title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-line divide-y">
                  {yearRows(chosen.result).map((row) => (
                    <tr key={row.month}>
                      <th scope="row" className="py-2 text-left font-medium">
                        {row.year}
                      </th>
                      {[
                        row.contributed,
                        row.withdrawn,
                        row.interest,
                        row.balance,
                        row.net,
                        row.real,
                      ].map((value, i) => (
                        <td key={i} className="py-2 pl-3 text-right whitespace-nowrap tabular-nums">
                          {brl(value)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-muted text-xs">
              Entrou, saiu e rendeu são os totais desde o começo, em valores da época.
            </p>
          </div>
        </details>
      </section>
    </>
  );
}

/** Projeção em faixa (ideia C2): o patrimônio de cada ano com o rendimento oscilando. */
export function ProbableRange({
  years,
  volatility,
}: {
  years: Chance["years"];
  volatility: string;
}) {
  const now = currentMonth();
  const months = years.map((year) => shiftMonth(now, year.month));
  const line = (key: "low" | "middle" | "high", name: string, color: string) => ({
    key,
    name,
    color,
    main: key === "middle",
    values: years.map((year) => year[key]),
    texts: years.map((year) => about(year[key])),
  });
  return (
    <section aria-labelledby="simulador-faixa" className={CARD}>
      <div>
        <h2 id="simulador-faixa" className={CARD_TITLE}>
          Faixa provável
        </h2>
        <p className="text-muted text-sm">
          Quanto você pode ter em cada ano, em valores de hoje e já com o imposto descontado. Em 8
          de cada 10 simulações, o valor fica dentro da faixa.
        </p>
      </div>
      <IndexChart
        ariaLabel="Faixa provável do patrimônio em cada ano"
        baseline={0}
        formatTick={(value) => formatCompactMoney(value, "BRL")}
        dates={months.map((month) => `${month}-01`)}
        labels={months.map(formatMonth)}
        titles={months.map(formatMonthLong)}
        series={[
          line("high", "Se for bem", "var(--cat-3)"),
          line("middle", "No meio", "var(--cat-1)"),
          line("low", "Se for mal", "var(--cat-2)"),
        ]}
        band={RANGE}
      />
      <p className="text-muted text-xs">
        Cenário base com o rendimento oscilando {volatility.replace(".", ",")}% ao ano. É uma
        estimativa, não uma promessa: fora da faixa também acontece.
      </p>
    </section>
  );
}

function Line({ name, value, alert = false }: { name: string; value: string; alert?: boolean }) {
  return (
    <div className="flex justify-between gap-3">
      <dt>{name}</dt>
      <dd className={`text-right tabular-nums ${alert ? "text-loss font-medium" : "text-ink"}`}>
        {value}
      </dd>
    </div>
  );
}

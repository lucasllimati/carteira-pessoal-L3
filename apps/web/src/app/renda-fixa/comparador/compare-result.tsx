"use client";

import { useState } from "react";

import { IndexChart } from "@/components/charts/index-chart";
import { Segmented } from "@/components/segmented";
import {
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_2,
  KPI_LABEL,
  LABEL,
  NOTICE,
  SUBTITLE,
} from "@/components/ui";
import type * as api from "@/lib/api";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import {
  addMonths,
  against,
  type CompareInput,
  type CompareRow,
  leaderOf,
  leadership,
  rankOptions,
  TERMS,
} from "@/lib/fixed-income-compare";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatShare,
  toChartNumber,
} from "@/lib/format";

export type Answer = {
  rows: CompareRow[];
  input: CompareInput;
  comparison: api.FixedIncomeComparison;
  /** Com juros ou inflação diferentes dos de hoje. */
  scenario?: boolean;
};

/** Uma cor por opção, na ordem em que foram postas: não muda com a colocação. */
const COLORS = [1, 2, 3, 4, 5, 6].map((n) => `var(--cat-${n})`);
const money = (value: string) => formatMoney(value, "BRL");
const signed = (value: string) =>
  value === "0.00"
    ? "igual"
    : `${value.startsWith("-") ? "-" : "+"}${money(value.replace("-", ""))}`;

const Dot = ({ color }: { color: string }) => (
  <span
    aria-hidden="true"
    className="size-2.5 shrink-0 rounded-sm forced-color-adjust-none"
    style={{ background: color }}
  />
);

/** Do maior líquido para o menor, o caminho até o resgate e o mesmo dinheiro em outros prazos. */
export function CompareResult({ rows, input, comparison, scenario = false }: Answer) {
  const [chosen, setChosen] = useState<number | null>(null);
  const [metric, setMetric] = useState<"gap" | "net">("gap");
  const { premises, curve, today } = comparison;
  const ranked = rankOptions(rows, input, comparison);
  const titles = rows.map((row) => ranked.find((option) => option.id === row.id)?.title ?? "");
  // A referência apagada volta a ser a primeira opção.
  const base = Math.max(
    0,
    rows.findIndex((row) => row.id === chosen),
  );
  const nets = comparison.results.map((result) => result?.net ?? null);
  const gaps = against(nets, base);
  const widest = Math.max(
    1,
    ...comparison.results.map((r) => (r ? toChartNumber(subtractMoney(r.gross, input.amount)) : 0)),
  );
  const used = new Set(input.options.map((option) => option.indexer.kind));
  // O CDI entra sempre: é ele que mede o "CDB equivalente".
  const assumed = [
    premises?.cdi_annual_pct && `CDI de ${formatShare(premises.cdi_annual_pct)} ao ano`,
    used.has("selic") &&
      premises?.selic_annual_pct &&
      `Selic de ${formatShare(premises.selic_annual_pct)} ao ano`,
    used.has("ipca") &&
      premises?.ipca_12m_pct &&
      `IPCA de ${formatShare(premises.ipca_12m_pct)} ao ano`,
  ].filter(Boolean);
  const path = [
    { until: today, nets: rows.map(() => input.amount) },
    ...curve.filter((point) => point.until <= input.until),
  ];
  const shown = path.map((point) => (metric === "gap" ? against(point.nets, base) : point.nets));
  const turns = leadership(path.slice(1));
  const terms = TERMS.flatMap((term) => {
    const point = curve.find((p) => p.until === addMonths(today, term.months));
    return point ? [{ ...term, nets: point.nets, best: leaderOf(point.nets) }] : [];
  });
  return (
    <>
      <section aria-labelledby="comparador-resultado" className={CARD}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="comparador-resultado" className={CARD_TITLE}>
              {money(input.amount)} até {formatDate(input.until)}
            </h2>
            <p className={SUBTITLE}>Do que deixa mais dinheiro no bolso para o que deixa menos.</p>
          </div>
          {rows.length > 1 && (
            <label className={LABEL}>
              Comparar com
              <select
                value={rows[base].id}
                onChange={(event) => setChosen(Number(event.target.value))}
                className={FIELD}
              >
                {rows.map((row, i) => (
                  <option key={row.id} value={row.id}>
                    {titles[i]}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <ol className="divide-line flex flex-col divide-y">
          {ranked.map((option) => {
            const index = rows.findIndex((row) => row.id === option.id);
            const gap = gaps[index];
            return (
              <li key={option.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
                <h3 className="flex flex-wrap items-center gap-2 font-semibold">
                  <Dot color={COLORS[index]} />
                  {option.title}
                  {option.best && (
                    <span className="bg-mist text-brand rounded-full px-2.5 py-0.5 text-xs font-semibold">
                      Maior líquido
                    </span>
                  )}
                  {index !== base && gap !== null && (
                    <span className="text-muted text-sm font-normal tabular-nums">
                      {signed(gap)} {gap === "0.00" ? "a" : "contra"} {titles[base]}
                    </span>
                  )}
                </h3>
                {option.outcome ? (
                  <>
                    <GainBar
                      outcome={option.outcome}
                      amount={input.amount}
                      widest={widest}
                      color={COLORS[index]}
                    />
                    <Outcome outcome={option.outcome} />
                  </>
                ) : (
                  <p className="text-muted text-sm">
                    Sem cálculo agora: o Banco Central não respondeu com o índice desta opção. Tente
                    de novo mais tarde.
                  </p>
                )}
              </li>
            );
          })}
        </ol>
      </section>

      <section aria-labelledby="comparador-caminho" className={CARD}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1 basis-72">
            <h2 id="comparador-caminho" className={CARD_TITLE}>
              E se você resgatar antes?
            </h2>
            <p className={SUBTITLE}>
              {metric === "gap"
                ? `Quanto cada opção deixa a mais ou a menos que ${titles[base]}, já sem o imposto, em cada data de resgate.`
                : "Quanto cada opção deixa no bolso, já sem o imposto, em cada data de resgate."}
            </p>
          </div>
          <Segmented
            label="O que mostrar no gráfico"
            options={[
              { value: "gap", label: "Diferença" },
              { value: "net", label: "Valor recebido" },
            ]}
            value={metric}
            onChange={setMetric}
          />
        </div>
        <IndexChart
          dates={path.map((p) => p.until)}
          labels={path.map((p) => formatMonth(p.until.slice(0, 7)))}
          titles={path.map((p) => `Resgate em ${formatDate(p.until)}`)}
          ariaLabel="Valor líquido de cada opção pela data do resgate"
          baseline={metric === "gap" ? 0 : toChartNumber(input.amount)}
          formatTick={(value) => formatCompactMoney(value, "BRL", false)}
          help={[
            "Cada linha é uma opção. Passe o mouse ou toque para ver os valores de um dia.",
            "Os degraus são os dias em que a alíquota do imposto cai.",
          ]}
          series={rows.map((row, i) => ({
            key: String(row.id),
            name: titles[i],
            color: COLORS[i],
            main: i === base,
            values: shown.map((values) => {
              const value = values[i];
              return value === null ? null : toChartNumber(value);
            }),
            texts: shown.map((values) => {
              const value = values[i];
              if (value === null) return "sem cálculo";
              return metric === "gap" ? signed(value) : money(value);
            }),
          }))}
        />
        {turns.length > 0 && rows.length > 1 && (
          <div>
            <h3 className="font-semibold">Quem fica na frente</h3>
            <ul className="mt-1 flex flex-col gap-1 text-sm">
              {turns.map(({ leader, from, until }) => (
                <li key={from} className="flex items-center gap-2">
                  <Dot color={COLORS[leader]} />
                  <span>
                    {turns.length === 1
                      ? `${titles[leader]}, em todas as datas calculadas.`
                      : `${formatDate(from)}${from === until ? "" : ` a ${formatDate(until)}`}: ${titles[leader]}`}
                  </span>
                </li>
              ))}
            </ul>
            {turns.length > 1 && (
              <p className="text-muted mt-1 text-xs">
                Pelas datas calculadas; a troca exata pode cair entre uma e outra.
              </p>
            )}
          </div>
        )}
      </section>

      {terms.length > 0 && (
        <section aria-labelledby="comparador-prazos" className={CARD}>
          <div>
            <h2 id="comparador-prazos" className={CARD_TITLE}>
              O mesmo dinheiro em outros prazos
            </h2>
            <p className={SUBTITLE}>
              Quanto cada opção deixa no bolso. Em destaque, a maior de cada prazo.
            </p>
          </div>
          <div
            role="region"
            aria-label="Valor líquido por prazo"
            tabIndex={0}
            className="focus-visible:outline-brand relative overflow-x-auto focus-visible:outline-2"
          >
            <table className="w-full text-sm tabular-nums">
              <thead>
                <tr className="text-muted border-line border-b text-left">
                  <th scope="col" className="py-2 pr-3 font-medium">
                    Opção
                  </th>
                  {terms.map((term) => (
                    <th
                      key={term.months}
                      scope="col"
                      className="px-3 py-2 text-right font-medium whitespace-nowrap"
                    >
                      {term.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {rows.map((row, i) => (
                  <tr key={row.id}>
                    <th scope="row" className="py-2 pr-3 text-left font-medium">
                      <span className="flex items-center gap-2">
                        <Dot color={COLORS[i]} />
                        {titles[i]}
                      </span>
                    </th>
                    {terms.map((term) => {
                      const value = term.nets[i];
                      const best = term.best === i && rows.length > 1;
                      return (
                        <td
                          key={term.months}
                          className={`px-3 py-2 text-right whitespace-nowrap ${best ? "bg-mist text-brand font-semibold" : ""}`}
                        >
                          {value === null ? "—" : money(value)}
                          {best && <span className="sr-only"> (maior do prazo)</span>}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section aria-label="Como a conta é feita" className={CARD}>
        <div className={`${NOTICE} flex flex-col gap-2`}>
          {assumed.length > 0 && (
            <p>
              Supõe {new Intl.ListFormat("pt-BR").format(assumed as string[])} até o resgate,{" "}
              {scenario
                ? "no cenário que você escolheu. É uma suposição, não uma previsão."
                : "como nos últimos dados do Banco Central. Se mudarem, o resultado muda."}
            </p>
          )}
          <p>
            &quot;CDB equivalente&quot; é quanto do CDI um CDB teria de pagar para deixar o mesmo
            dinheiro, já com o imposto dele.
          </p>
          <p>
            Confira se dá para resgatar na data: letras e CDBs podem ter carência. No Tesouro, a
            taxa de custódia da B3 e os juros semestrais não entram e, antes do vencimento, vale o
            preço do dia.
          </p>
        </div>
        <p className="text-muted text-xs">
          IOF e IR estimados: tabela regressiva da Lei 11.033/2004 e IOF do Decreto 6.306/2007; LCI,
          LCA, CRI, CRA e LIG emitidos e aplicados até 31/12/2026 são isentos e, desde 2027, pagam
          5% (Lei 15.588/2026). Título antigo comprado de outro investidor depois de 2026 segue
          isento, mas aqui aparece com 5%. Antes de 30 dias, o IOF de LCI e LIG não entra na conta.
          Confira com um contador; regras podem mudar. Não é recomendação de compra.
        </p>
      </section>
    </>
  );
}

/** O que rendeu, partido no que fica e no que vai de imposto; a maior barra é a que mais rendeu. */
function GainBar({
  outcome,
  amount,
  widest,
  color,
}: {
  outcome: api.FixedIncomeOutcome;
  amount: string;
  widest: number;
  color: string;
}) {
  const gain = subtractMoney(outcome.net, amount);
  const tax = sumMoney([outcome.income_tax, outcome.iof]);
  const width = (value: string) => `${(Math.max(0, toChartNumber(value)) / widest) * 100}%`;
  return (
    <div className="flex flex-col gap-1">
      <div aria-hidden="true" className="bg-mist flex h-3 gap-0.5 overflow-hidden rounded-full">
        <span
          className="forced-color-adjust-none"
          style={{ width: width(gain), background: color }}
        />
        <span
          className="forced-color-adjust-none"
          style={{ width: width(tax), background: "var(--cat-other)" }}
        />
      </div>
      <p className="text-muted text-xs tabular-nums">
        Rende {money(gain)} para você e {money(tax)} de imposto
      </p>
    </div>
  );
}

function Outcome({ outcome }: { outcome: api.FixedIncomeOutcome }) {
  const taxes = [`IR ${formatMoney(outcome.income_tax, "BRL")}`];
  if (outcome.iof !== "0.00") taxes.push(`IOF ${formatMoney(outcome.iof, "BRL")}`);
  return (
    <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <div>
        <dt className={KPI_LABEL}>Você recebe</dt>
        <dd className={KPI_2}>{formatMoney(outcome.net, "BRL")}</dd>
      </div>
      <div>
        <dt className={KPI_LABEL}>Imposto</dt>
        <dd className="tabular-nums">
          {taxes.join(" + ")}
          <span className="text-muted block text-xs">
            de {formatMoney(outcome.gross, "BRL")} brutos
          </span>
        </dd>
      </div>
      <div>
        <dt className={KPI_LABEL}>Líquido ao ano</dt>
        <dd className="text-lg font-semibold tabular-nums">
          {outcome.net_annual_pct ? formatShare(outcome.net_annual_pct) : "—"}
        </dd>
      </div>
      <div>
        <dt className={KPI_LABEL}>CDB equivalente</dt>
        <dd className="text-lg font-semibold tabular-nums">
          {outcome.cdb_cdi_pct ? `${formatShare(outcome.cdb_cdi_pct)} do CDI` : "—"}
        </dd>
      </div>
    </dl>
  );
}

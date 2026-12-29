"use client";

import { useMemo, useState } from "react";

import { IndexChart } from "@/components/charts/index-chart";
import { Segmented } from "@/components/segmented";
import { CARD, CARD_TITLE, CHIP, SUBTITLE } from "@/components/ui";
import type { DollarAccount } from "@/lib/api";
import { type ChartKind, chartLines } from "@/lib/dollar-account";
import { type CurrencyCode, formatCompactMoney, formatDate, formatMonth } from "@/lib/format";

const KINDS = [
  { value: "value", label: "Valor" },
  { value: "rate", label: "Preço do dólar" },
  { value: "costs", label: "Taxas e impostos" },
] as const;

const TEXT: Record<ChartKind, string> = {
  value: "Quanto você colocou e quanto vale: os ativos mais o saldo parado.",
  rate: "O dólar oficial (PTAX de venda). Cada bolinha é uma compra sua, com IOF e taxa.",
  costs: "Tudo somado desde o começo, em reais.",
};
const POINT = "Passe o mouse, toque ou use as setas para ver cada dia.";

/** Três visões, uma medida em cada eixo, e cada linha pode ser desligada. */
export function DollarChart({ account, hidden }: { account: DollarAccount; hidden: boolean }) {
  const [kind, setKind] = useState<ChartKind>("value");
  const [currency, setCurrency] = useState<CurrencyCode>("BRL");
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  const { points, conversions } = account;
  const lines = useMemo(
    () => chartLines(kind, currency, points, conversions, hidden),
    [kind, currency, points, conversions, hidden],
  );
  const shown = useMemo(
    () => lines.filter((s) => !off.has(`${kind}-${s.key}`)),
    [lines, off, kind],
  );
  const axis = useMemo(
    () => ({
      dates: points.map((p) => p.date),
      labels: points.map((p) => formatMonth(p.date.slice(0, 7))),
      titles: points.map((p) => formatDate(p.date)),
    }),
    [points],
  );
  // O preço nunca parte do zero: a linha de referência é o primeiro valor que houver.
  const start = lines[0]?.values.find((v) => v !== null);
  const rate = kind === "rate";

  function toggle(key: string) {
    const next = new Set(off);
    if (!next.delete(key)) next.add(key);
    setOff(next);
  }

  return (
    <section aria-labelledby="dolar-no-tempo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="dolar-no-tempo" className={CARD_TITLE}>
          Ao longo do tempo
        </h2>
        <p className={SUBTITLE}>{TEXT[kind]}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Segmented label="O que ver no gráfico" value={kind} onChange={setKind} options={KINDS} />
        {kind === "value" && (
          <Segmented
            label="Moeda do gráfico"
            value={currency}
            onChange={setCurrency}
            options={[
              { value: "BRL", label: "R$" },
              { value: "USD", label: "US$" },
            ]}
          />
        )}
      </div>
      {lines.length > 1 && (
        <div role="group" aria-label="Linhas do gráfico" className="flex flex-wrap gap-2">
          {lines.map((s) => (
            <button
              key={s.key}
              type="button"
              aria-pressed={!off.has(`${kind}-${s.key}`)}
              onClick={() => toggle(`${kind}-${s.key}`)}
              className={CHIP}
            >
              {s.name}
            </button>
          ))}
        </div>
      )}
      {points.length < 2 || shown.length === 0 ? (
        <p className="text-muted text-sm">
          {lines.length > 0 && shown.length === 0
            ? "Ligue uma linha para ver o gráfico."
            : "Ainda não há o que mostrar aqui."}
        </p>
      ) : (
        <IndexChart
          {...axis}
          series={shown}
          ariaLabel={`${KINDS.find((k) => k.value === kind)?.label} ao longo do tempo`}
          baseline={rate ? (start ?? 0) : 0}
          rangeFloor={rate ? 0.05 : 1}
          formatTick={(value) =>
            rate
              ? `R$ ${value.toFixed(2).replace(".", ",")}`
              : formatCompactMoney(value, kind === "costs" ? "BRL" : currency, hidden)
          }
          help={[TEXT[kind], POINT]}
        />
      )}
    </section>
  );
}

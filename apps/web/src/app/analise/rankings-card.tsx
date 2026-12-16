"use client";

import { useState } from "react";

import type { RankingKind } from "@/lib/analysis";
import { rankings } from "@/lib/analysis";
import type { Position } from "@/lib/api";
import { formatMoney, formatPercent, toChartNumber } from "@/lib/format";
import { CARD } from "@/components/ui";

const KINDS: { value: RankingKind; label: string; quotes?: boolean; percent?: boolean }[] = [
  { value: "weight", label: "Mais investidas", percent: true },
  { value: "invested", label: "Maior valor aplicado" },
  { value: "market", label: "Maior valor de mercado" },
  { value: "loss", label: "Maior prejuízo", quotes: true },
  { value: "drop", label: "Maiores quedas hoje", quotes: true, percent: true },
  { value: "income", label: "Mais proventos" },
];

/** Top 5 por critério: barras numa cor só, com o valor escrito em cada linha. */
export function RankingsCard({
  positions,
  hidden,
  quotes,
}: {
  positions: Position[];
  hidden: boolean;
  quotes: boolean;
}) {
  const [kind, setKind] = useState<RankingKind>("weight");
  const option = KINDS.find((k) => k.value === kind) ?? KINDS[0];
  const items = rankings(positions, kind);
  const max = Math.max(...items.map((item) => Math.abs(toChartNumber(item.value))), 0);

  return (
    <section aria-labelledby="rankings" className={CARD}>
      <h2 id="rankings" className="font-display text-lg font-semibold">
        Rankings
      </h2>
      <div role="group" aria-label="Critério do ranking" className="flex flex-wrap gap-2">
        {KINDS.map((k) => (
          <button
            key={k.value}
            type="button"
            aria-pressed={k.value === kind}
            onClick={() => setKind(k.value)}
            className={`focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2 ${
              k.value === kind
                ? "bg-accent text-on-accent border-transparent font-semibold"
                : "border-line text-muted hover:text-ink"
            }`}
          >
            {k.label}
          </button>
        ))}
      </div>
      {option.quotes && !quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para ver este ranking.</p>
      ) : items.length === 0 ? (
        <p className="text-muted text-sm">Nenhum ativo neste critério agora.</p>
      ) : (
        <ol className="flex flex-col gap-3" aria-label={option.label}>
          {items.map((item, index) => {
            const size = max > 0 ? (Math.abs(toChartNumber(item.value)) / max) * 100 : 0;
            const text = option.percent
              ? formatPercent(item.value, hidden && kind === "weight").replace("+", "")
              : formatMoney(item.value, item.currency, hidden);
            return (
              <li
                key={item.ticker}
                className="grid grid-cols-[1.5rem_5.5rem_1fr_auto] items-center gap-3 text-sm"
              >
                <span className="text-muted tabular-nums">{index + 1}º</span>
                <span className="truncate font-semibold">{item.ticker}</span>
                <span aria-hidden="true" className="bg-mist block h-2 overflow-hidden rounded-full">
                  <span
                    className="bg-chart block h-full rounded-full"
                    style={{ width: `${hidden ? 0 : size}%` }}
                  />
                </span>
                <span className="tabular-nums">{text}</span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

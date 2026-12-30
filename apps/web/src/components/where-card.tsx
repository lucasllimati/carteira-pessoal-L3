"use client";

import Link from "next/link";
import { useState } from "react";

import type { ClassSlice, Position, WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatShare, toChartNumber } from "@/lib/format";
import { targetGap } from "@/lib/rebalance";
import { assetWhere, classWhere, type WhereGoal, type WhereRow } from "@/lib/where-money";

import { Card, CardHeader } from "./card";
import { Segmented } from "./segmented";
import { BTN_LINK } from "./ui";
import { WhatIfButton } from "./what-if-modal";

const FIRST = 7;

/** Onde está o dinheiro: por classe ou por ativo, com a meta e quanto passa ou falta. */
export function WhereCard({
  positions,
  classes,
  own,
  currency,
  hidden,
  watch = [],
}: {
  /** Já na moeda da tela. */
  positions: Position[];
  classes: ClassSlice[];
  /** Os mesmos, cada um na moeda dele: é nela que a meta vale. */
  own: { positions: Position[]; classes: ClassSlice[] };
  currency: CurrencyCode;
  hidden: boolean;
  /** Os acompanhados, para "Ver na minha carteira". */
  watch?: WatchItem[];
}) {
  const [view, setView] = useState<"classes" | "assets">("classes");
  const [everything, setEverything] = useState(false);
  const rows =
    view === "classes" ? classWhere(classes, own.classes) : assetWhere(positions, own.positions);
  const shown = everything ? rows : rows.slice(0, FIRST);
  const anyGoal = rows.some((row) => row.goals.length > 0);
  return (
    <Card labelledBy="onde-esta" className="@container">
      <CardHeader
        id="onde-esta"
        title="Onde está o dinheiro"
        action={
          <Segmented
            label="Agrupar por"
            value={view}
            onChange={setView}
            options={[
              { value: "classes", label: "Por classe" },
              { value: "assets", label: "Por ativo" },
            ]}
          />
        }
      />
      <ol className="flex flex-col gap-3.5">
        {shown.map((row) => (
          <WhereLine key={row.key} row={row} currency={currency} hidden={hidden} />
        ))}
      </ol>
      {rows.length > FIRST && (
        <button type="button" onClick={() => setEverything(!everything)} className={BTN_LINK}>
          {everything ? "Mostrar menos" : `Mostrar todos (${rows.length})`}
        </button>
      )}
      <p className="text-muted text-xs">
        O % é sobre a carteira inteira, sem a reserva.
        {view === "assets"
          ? " A meta de um ativo é dentro da classe dele. Renda fixa e outros estão em Por classe."
          : anyGoal
            ? rows.some((row) => markOf(row) !== null)
              ? " O traço na barra é a meta."
              : ""
            : " Defina as metas em Posições para ver quanto falta em cada classe."}
      </p>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/carteira" className={BTN_LINK}>
          Ver posições e metas
        </Link>
        <WhatIfButton
          watch={watch}
          positions={positions}
          classes={classes}
          currency={currency}
          hidden={hidden}
        />
      </div>
    </Card>
  );
}

/** O traço só faz sentido quando a meta é % da mesma carteira que a barra. */
const markOf = (row: WhereRow) =>
  row.base === null && row.goals.length === 1 ? row.goals[0].target : null;

export function WhereLine({
  row,
  currency,
  hidden,
}: {
  row: WhereRow;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const mark = markOf(row);
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 @lg:grid-cols-[7.5rem_minmax(0,1fr)_4rem_8rem]">
      <span className="truncate text-sm font-semibold">{row.label}</span>
      <span className="text-right text-sm tabular-nums @lg:order-last">
        {formatMoney(row.value, currency, hidden)}
      </span>
      <span aria-hidden="true" className="bg-mist relative h-2 rounded-full">
        <span
          className="bg-chart block h-full rounded-full"
          // A trilha é a carteira inteira: 40% enche 40%.
          style={{ width: `${Math.max(toChartNumber(row.weight), 1.5)}%` }}
        />
        {mark !== null && !hidden && (
          <span
            className="bg-ink absolute -top-0.5 h-3 w-0.5 rounded-full"
            style={{ left: `calc(${Math.min(toChartNumber(mark), 100)}% - 1px)` }}
          />
        )}
      </span>
      <span className="text-muted text-right text-sm tabular-nums">
        {formatShare(row.weight, hidden)}
      </span>
      {row.goals.map((goal) => (
        <span
          key={goal.currency}
          className="text-muted col-span-2 text-xs tabular-nums @lg:order-last @lg:col-span-4"
        >
          {goalText(goal, row.base, hidden)}
        </span>
      ))}
    </li>
  );
}

/** "Meta 40% · faltam R$ 1.200,00", com a base quando ela não é a da barra. */
export function goalText(goal: WhereGoal, base: string | null, hidden: boolean): string {
  const of =
    base === null
      ? ""
      : ` ${base === "moeda" ? (goal.currency === "BRL" ? "dos reais" : "dos dólares") : `de ${base}`} (hoje ${formatShare(goal.weight, hidden)})`;
  const gap = targetGap(goal.gap);
  const amount = gap ? formatMoney(gap.amount, goal.currency, hidden) : "";
  const distance =
    gap === null
      ? ""
      : gap.kind === "on_target"
        ? " · na meta"
        : gap.kind === "missing"
          ? ` · faltam ${amount}`
          : ` · ${amount} acima`;
  return `Meta ${formatShare(goal.target, hidden)}${of}${distance}`;
}

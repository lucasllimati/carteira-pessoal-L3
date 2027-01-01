"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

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

/**
 * Onde está o dinheiro: por classe ou por ativo. Na linha, só a barra com o traço da meta; passar
 * o mouse, focar ou tocar mostra quanto passa ou falta.
 */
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
          : ""}
        {anyGoal
          ? !hidden && " O traço é a meta: passe o mouse ou toque para ver quanto falta ou passa."
          : view === "classes" &&
            " Defina as metas em Posições para ver quanto falta em cada classe."}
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

export function WhereLine({
  row,
  currency,
  hidden,
}: {
  row: WhereRow;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [open, setOpen] = useState(false);
  const line = useRef<HTMLLIElement>(null);
  const id = useId();
  const hasGoal = row.goals.length > 0 && !hidden;

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    const onPointer = (event: PointerEvent) => {
      if (!line.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  // A meta é dentro da moeda e a barra é a carteira inteira: sem dizer "dos reais", o traço em
  // 14% com "30%" embaixo parecia no lugar errado.
  const share =
    row.base === "moeda" ? (row.goals[0]?.currency === "USD" ? " dos dólares" : " dos reais") : "";
  const edge = share === "" ? "1.25rem" : "3rem";

  const bar = (
    <>
      <span aria-hidden="true" className="bg-mist relative block h-2 w-full rounded-full">
        <span
          className="bg-chart block h-full rounded-full"
          // A trilha é a carteira inteira: 40% enche 40%.
          style={{ width: `${Math.max(toChartNumber(row.weight), 1.5)}%` }}
        />
        {row.mark !== null && !hidden && (
          <span
            className="bg-ink absolute -top-1 h-4 w-0.5 rounded-full"
            style={{ left: `calc(${row.mark}% - 1px)` }}
          />
        )}
      </span>
      {hasGoal && (
        <span aria-hidden="true" className="text-muted relative block h-4 w-full text-xs">
          <span
            className="absolute top-1 -translate-x-1/2 whitespace-nowrap tabular-nums"
            // Nas pontas o número para antes da borda.
            style={{ left: `clamp(${edge}, ${row.mark ?? 0}%, calc(100% - ${edge}))` }}
          >
            {row.mark !== null && `${shortShare(row.goals[0].target)}${share}`}
          </span>
          {row.mark === null && (
            <span className="absolute top-1 left-0 tabular-nums">
              {`meta ${row.goals.map((goal) => shortShare(goal.target)).join(" e ")}`}
            </span>
          )}
        </span>
      )}
    </>
  );

  return (
    <li
      ref={line}
      onPointerEnter={(event) => event.pointerType === "mouse" && setOpen(true)}
      onPointerLeave={(event) => event.pointerType === "mouse" && setOpen(false)}
      className="relative grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-4 gap-y-1 @lg:grid-cols-[7.5rem_minmax(0,1fr)_4rem_8rem]"
    >
      <span className="truncate text-sm font-semibold">{row.label}</span>
      <span className="text-right text-sm tabular-nums @lg:order-last">
        {formatMoney(row.value, currency, hidden)}
      </span>
      {hasGoal ? (
        <button
          type="button"
          aria-label={`Meta de ${row.label}`}
          aria-expanded={open}
          aria-controls={id}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onClick={() => setOpen(true)}
          className="focus-visible:outline-brand block min-h-0 w-full cursor-help rounded py-1.5 focus-visible:outline-2"
        >
          {bar}
        </button>
      ) : (
        <span className="py-1.5">{bar}</span>
      )}
      <span className="text-muted text-right text-sm tabular-nums">
        {formatShare(row.weight, hidden)}
      </span>
      {hasGoal && (
        <span
          id={id}
          role="status"
          className={`bg-surface border-line pointer-events-none absolute top-full left-0 z-20 -mt-1 flex w-max max-w-full flex-col gap-2 rounded-xl border px-3 py-2.5 text-sm shadow-lg @lg:left-[8.5rem] ${open ? "" : "hidden"}`}
        >
          {open &&
            row.goals.map((goal) => {
              const { distance, detail } = goalText(goal, row.base);
              return (
                <span key={goal.currency} className="flex flex-col tabular-nums">
                  <span className="font-semibold">{distance}</span>
                  <span className="text-muted text-xs">{detail}</span>
                </span>
              );
            })}
        </span>
      )}
    </li>
  );
}

/** "30,00" → "30%"; "12,50" → "12,5%". */
const shortShare = (value: string) =>
  formatShare(value)
    .replace(/(,\d*?)0+%$/, "$1%")
    .replace(",%", "%");

/** O que a caixa diz: "R$ 1.200,00 acima da meta" e "Hoje 66,50% dos reais · meta 30,00%". */
export function goalText(
  goal: WhereGoal,
  base: string | null,
): { distance: string; detail: string } {
  const of =
    base === null
      ? ""
      : base === "moeda"
        ? goal.currency === "BRL"
          ? " dos reais"
          : " dos dólares"
        : ` de ${base}`;
  const gap = targetGap(goal.gap);
  const amount = gap ? formatMoney(gap.amount, goal.currency) : "";
  return {
    distance:
      gap === null
        ? "Sem a diferença em dinheiro"
        : gap.kind === "on_target"
          ? "Na meta"
          : gap.kind === "missing"
            ? `Faltam ${amount} para a meta`
            : `${amount} acima da meta`,
    detail: `Hoje ${formatShare(goal.weight)}${of} · meta ${formatShare(goal.target)}`,
  };
}

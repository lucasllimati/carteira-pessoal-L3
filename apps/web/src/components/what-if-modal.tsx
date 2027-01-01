"use client";

import { useState } from "react";

import type { ClassSlice, Position, WatchItem } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatShare, toChartNumber } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { notHeld, whatIf, type WhatIfRow } from "@/lib/what-if";

import { Modal } from "./modal";
import { MoneyInput } from "./number-input";
import { Segmented } from "./segmented";
import { BTN_SECONDARY, FIELD } from "./ui";

const FIRST = 12;

type Props = {
  watch: WatchItem[];
  /** Já na moeda da tela. */
  positions: Position[];
  classes: ClassSlice[];
  currency: CurrencyCode;
  hidden: boolean;
};

/** Botão e janela "Ver na minha carteira"; some quando não há acompanhado fora dela. */
export function WhatIfButton({ watch, ...rest }: Props) {
  const [open, setOpen] = useState(false);
  const items = notHeld(watch, rest.positions);
  if (items.length === 0) return null;
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={BTN_SECONDARY}>
        Ver na minha carteira
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="E se eu tivesse estes ativos?" wide>
        <WhatIf watch={items} {...rest} />
      </Modal>
    </>
  );
}

export function WhatIf({ watch, positions, classes, currency, hidden }: Props) {
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [view, setView] = useState<"classes" | "assets">("classes");
  const amounts = watch.map((item) => ({
    ticker: item.ticker,
    asset_class: item.asset_class,
    custom_class: item.custom_class,
    amount: parseDecimalInput(typed[item.ticker] ?? "", 2) ?? "0.00",
  }));
  const result = whatIf(classes, positions, amounts);
  const rows = result[view];
  const shown = rows.filter((row, i) => i < FIRST || row.touched);
  return (
    <div className="flex flex-col gap-5">
      <p className="text-muted text-sm">
        Escreva quanto poria em cada um, {currency === "BRL" ? "em reais" : "em dólares"}. É só uma
        simulação: nada é gravado nem entra na carteira.
      </p>
      <div className="grid gap-6 md:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]">
        <ul className="flex flex-col gap-3" aria-label="Quanto pôr em cada acompanhado">
          {watch.map((item) => (
            <li key={item.ticker}>
              <label className="flex items-center gap-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{item.ticker}</span>
                  <span className="text-muted block text-xs">{CLASS_LABEL[item.asset_class]}</span>
                </span>
                <span className="w-32 shrink-0">
                  <MoneyInput
                    value={typed[item.ticker] ?? ""}
                    onChange={(event) => setTyped({ ...typed, [item.ticker]: event.target.value })}
                    placeholder="0,00"
                    className={FIELD}
                  />
                </span>
              </label>
            </li>
          ))}
        </ul>
        <div className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Segmented
              label="Ver os pesos"
              value={view}
              onChange={setView}
              options={[
                { value: "classes", label: "Por classe" },
                { value: "assets", label: "Por ativo" },
              ]}
            />
            <p className="text-muted text-sm tabular-nums">
              A carteira iria a {formatMoney(result.total, currency, hidden)}
            </p>
          </div>
          <ul className="flex flex-col gap-3" aria-live="polite">
            {shown.map((row) => (
              <WeightLine key={row.key} row={row} hidden={hidden} />
            ))}
          </ul>
          {shown.length < rows.length && (
            <p className="text-muted text-xs">
              E mais {rows.length - shown.length} menores, que só perdem um pouco de peso.
            </p>
          )}
          <p className="text-muted text-xs">
            A barra é o peso depois; o traço, o de hoje. O % é sobre a carteira inteira, sem a
            reserva.
          </p>
        </div>
      </div>
    </div>
  );
}

function WeightLine({ row, hidden }: { row: WhatIfRow; hidden: boolean }) {
  return (
    <li className="flex flex-col gap-1 text-sm">
      <span className="flex items-baseline justify-between gap-3">
        <span className={`truncate ${row.touched ? "font-semibold" : ""}`}>{row.label}</span>
        <span className="text-muted shrink-0 tabular-nums">
          {formatShare(row.before, hidden)} →{" "}
          <span className="text-ink font-semibold">{formatShare(row.after, hidden)}</span>
        </span>
      </span>
      {!hidden && (
        <span aria-hidden="true" className="bg-mist relative h-2 rounded-full">
          <span
            className={`${row.touched ? "bg-brand" : "bg-chart"} block h-full rounded-full`}
            style={{ width: `${toChartNumber(row.after)}%` }}
          />
          <span
            className="bg-ink absolute -top-0.5 h-3 w-0.5 rounded-full"
            style={{ left: `calc(${toChartNumber(row.before)}% - 1px)` }}
          />
        </span>
      )}
    </li>
  );
}

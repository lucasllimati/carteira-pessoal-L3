"use client";

import { useState } from "react";

import { BTN_SECONDARY } from "@/components/ui";

const SHOWN = 8;

/**
 * Proventos de um período por ativo, do maior para o menor: os primeiros na tela e o resto num
 * toque. A impressão leva todos, em duas colunas quando são muitos.
 */
export function IncomeByTicker({
  items,
  money,
}: {
  items: readonly { ticker: string; amount: string }[];
  money: (value: string) => string;
}) {
  const [all, setAll] = useState(false);
  return (
    <>
      <ul
        className={`bg-surface divide-line divide-y rounded-2xl text-sm ${items.length > 4 ? "print:columns-2" : ""}`}
      >
        {items.map((item, index) => (
          <li
            key={item.ticker}
            className={`justify-between gap-3 px-4 py-2.5 ${all || index < SHOWN ? "flex" : "hidden print:flex"}`}
          >
            <span className="font-semibold">{item.ticker}</span>
            <span className="tabular-nums">{money(item.amount)}</span>
          </li>
        ))}
      </ul>
      {items.length > SHOWN && !all && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className={`${BTN_SECONDARY} self-center print:hidden`}
        >
          Ver os {items.length} ativos
        </button>
      )}
    </>
  );
}

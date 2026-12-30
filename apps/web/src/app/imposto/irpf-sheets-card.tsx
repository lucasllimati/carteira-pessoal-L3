"use client";

import { useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { Irpf } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { type IrpfSheet, irpfSheets } from "@/lib/irpf-sheets";
import { readOwn, writeOwn } from "@/lib/person-store";

const FILLED_KEY = "carteira:irpf-sheets";

/** A declaração por ficha do programa: caminho, subtotal, copiar e a marca de "preenchida". */
export function IrpfSheetsCard({ irpf, hidden }: { irpf: Irpf; hidden: boolean }) {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  return (
    <SheetsList
      key={irpf.year}
      sheets={irpfSheets(irpf)}
      year={irpf.year}
      email={email}
      hidden={hidden}
    />
  );
}

function SheetsList({
  sheets,
  year,
  email,
  hidden,
}: {
  sheets: IrpfSheet[];
  year: number;
  email: string;
  hidden: boolean;
}) {
  const storageKey = `${FILLED_KEY}:${year}`;
  const [filled, setFilled] = useState(
    () => new Set((readOwn(storageKey, email) ?? "").split(",").filter(Boolean)),
  );
  const todo = sheets.filter((sheet) => !sheet.empty);
  const done = todo.filter((sheet) => filled.has(sheet.key)).length;
  function toggle(key: string) {
    const next = new Set(filled);
    if (!next.delete(key)) next.add(key);
    writeOwn(storageKey, email, [...next].join(","));
    setFilled(next);
  }
  return (
    <section aria-labelledby="fichas" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="fichas" className={CARD_TITLE}>
            Por ficha do programa
          </h2>
          <p className={SUBTITLE}>
            Onde clicar no programa da Receita e o que levar. Marque a ficha depois de preencher; a
            marca fica só neste navegador.
          </p>
        </div>
        {todo.length > 0 && (
          <p className="text-sm font-semibold" aria-live="polite">
            {done} de {todo.length} preenchidas
          </p>
        )}
      </div>
      <ul className="divide-line divide-y">
        {sheets.map((sheet) => (
          <SheetRow
            key={sheet.key}
            sheet={sheet}
            filled={filled.has(sheet.key)}
            hidden={hidden}
            onToggle={() => toggle(sheet.key)}
          />
        ))}
      </ul>
    </section>
  );
}

export function SheetRow({
  sheet,
  filled,
  hidden,
  onToggle,
}: {
  sheet: IrpfSheet;
  filled: boolean;
  hidden: boolean;
  onToggle: () => void;
}) {
  return (
    <li className="flex flex-col gap-3 py-4 text-sm lg:flex-row lg:items-center">
      <div className="min-w-0 flex-1">
        <h3 className="font-semibold">
          {filled && (
            <span aria-hidden="true" className="text-gain">
              ✓{" "}
            </span>
          )}
          {sheet.title}
        </h3>
        <p className="text-muted">{sheet.detail}</p>
        {!sheet.empty && (
          <ol aria-label="Caminho no programa" className="mt-1 flex flex-wrap gap-x-1.5 text-xs">
            {sheet.path.map((step, i) => (
              <li key={step}>
                {i > 0 && (
                  <span aria-hidden="true" className="text-muted">
                    ›{" "}
                  </span>
                )}
                {step}
              </li>
            ))}
          </ol>
        )}
      </div>
      {!sheet.empty && (
        <>
          <dl className="flex flex-wrap gap-x-6 gap-y-1 lg:justify-end">
            {sheet.totals.map((total) => (
              <div key={total.label}>
                <dt className="text-muted text-xs">{total.label}</dt>
                <dd className="font-semibold tabular-nums">
                  {formatMoney(total.value, "BRL", hidden)}
                </dd>
              </div>
            ))}
          </dl>
          <div className="flex flex-wrap items-center gap-3">
            <CopyButton text={sheet.copy} label={`Copiar a ficha ${sheet.title}`} hidden={hidden} />
            <a href={sheet.href} className={BTN_LINK}>
              Ver<span className="sr-only"> {sheet.title}</span>
            </a>
            <label className="flex min-h-11 items-center gap-2 sm:min-h-9">
              <input
                type="checkbox"
                checked={filled}
                onChange={onToggle}
                className="accent-brand size-4"
              />
              Preenchida<span className="sr-only">: {sheet.title}</span>
            </label>
          </div>
        </>
      )}
    </li>
  );
}

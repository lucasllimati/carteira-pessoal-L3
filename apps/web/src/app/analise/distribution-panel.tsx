"use client";

import Link from "next/link";
import { useState } from "react";

import { DonutChart, sliceColor } from "@/components/charts/donut-chart";
import { CHIP, BTN_LINK } from "@/components/ui";
import type { distribution, Dimension } from "@/lib/distribution";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import type { TargetView } from "@/lib/target-compare";

import { DistributionCompare } from "./distribution-compare";

const OTHER_KEY = "__outros__";

/** Onde a pessoa completa o que falta em cada visão. */
function fixFor(dimension: Dimension): { text: string; label: string; href: string } {
  if (dimension === "corretora") {
    return {
      text: "Tem compra ou aplicação sem corretora informada.",
      label: "Informar em Lançamentos",
      href: "/lancamentos",
    };
  }
  if (dimension === "categoria") {
    return {
      text: "Tem ativo sem categoria.",
      label: "Escolher no cadastro",
      href: "/cadastro",
    };
  }
  return {
    text: "Tem ativo sem essa informação no cadastro.",
    label: "Completar o cadastro",
    href: "/cadastro",
  };
}

/**
 * Um gráfico da distribuição: a rosca e a lista de uma visão (tipo, corretora, setor…). A lista
 * mostra as partes da rosca e abre as que ela junta em "Outros". Com metas, compara com elas
 * (e o gráfico passa a ocupar a linha toda).
 */
export function DistributionPanel({
  dimension,
  title,
  result,
  target,
  currency,
  hidden,
}: {
  dimension: Dimension;
  title: string;
  result: ReturnType<typeof distribution>;
  target: TargetView;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [compare, setCompare] = useState(false);
  const [all, setAll] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const active = hovered ?? pinned;
  const comparing = compare && target.ready;
  const id = `dist-${dimension}`;
  const totalLabel = result.quoted > 0 ? "Valor atual" : "Total";
  const folded = result.parts.filter((part) => part.folded).length;
  const missing = result.parts.some((part) => part.label.startsWith("Sem "));
  const fix = fixFor(dimension);

  return (
    <section
      aria-labelledby={id}
      className={`border-line @container min-w-0 rounded-xl border p-4 ${comparing ? "@4xl/grade:col-span-2" : ""}`}
    >
      <div className="flex min-h-9 flex-wrap items-center justify-between gap-2">
        <h3 id={id} className="font-semibold">
          {title}
        </h3>
        {target.ready && (
          <button
            type="button"
            aria-pressed={compare}
            onClick={() => setCompare(!compare)}
            className={CHIP}
          >
            Comparar com a meta
          </button>
        )}
      </div>
      {!target.ready && target.hint && <p className="text-muted text-sm">{target.hint}</p>}
      {comparing && target.ready ? (
        <DistributionCompare
          comparison={target.comparison}
          currency={currency}
          hidden={hidden}
          subject={dimension === "ativo" ? "ativo" : "tipo"}
          valueLabel={totalLabel}
          notes={target.notes}
        />
      ) : (
        <div className="mt-3 grid items-center gap-4 @md:grid-cols-[9.5rem_minmax(0,1fr)] @lg:grid-cols-[11rem_minmax(0,1fr)]">
          <div className="mx-auto w-full max-w-[13rem]">
            <DonutChart
              slices={result.slices.map((slice, index) => ({
                key: slice.key,
                label: slice.label,
                percent: slice.percent,
                text: formatMoney(slice.amount, currency, hidden),
                color: sliceColor(index, Boolean(slice.other)),
              }))}
              totalLabel={totalLabel}
              totalText={formatMoney(result.total, currency, hidden)}
              active={active}
              onActive={setHovered}
              ariaLabel={`Distribuição por ${title.toLowerCase()}: ${result.parts
                .map((s) => `${s.label} ${s.percent.toLocaleString("pt-BR")}%`)
                .join(", ")}`}
            />
          </div>
          <div className="min-w-0">
            <ol className="flex flex-col">
              {result.parts.map((part, index) => {
                if (part.folded && !all) return null;
                const sliceKey = part.folded ? OTHER_KEY : part.key;
                const highlighted = active === sliceKey;
                return (
                  <li key={part.key}>
                    <button
                      type="button"
                      aria-pressed={pinned === sliceKey}
                      onClick={() => setPinned(pinned === sliceKey ? null : sliceKey)}
                      onMouseEnter={() => setHovered(sliceKey)}
                      onMouseLeave={() => setHovered(null)}
                      onFocus={() => setHovered(sliceKey)}
                      onBlur={() => setHovered(null)}
                      className={`focus-visible:outline-brand grid w-full grid-cols-[0.75rem_minmax(0,1fr)_auto_3.25rem] items-center gap-2 rounded-lg px-1.5 py-1.5 text-left text-sm focus-visible:outline-2 ${highlighted ? "bg-mist" : ""}`}
                    >
                      <span
                        aria-hidden="true"
                        className="size-3 rounded-sm"
                        style={{ background: sliceColor(index, part.folded) }}
                      />
                      <span
                        title={part.label}
                        className={`min-w-0 font-medium break-words hyphens-auto ${pinned === sliceKey ? "" : "line-clamp-3"}`}
                      >
                        {part.label}
                        {part.folded && (
                          <span className="sr-only"> (junto em Outros na rosca)</span>
                        )}
                      </span>
                      <span className="tabular-nums">
                        {formatMoney(part.amount, currency, hidden)}
                      </span>
                      <span className="text-muted text-right tabular-nums">
                        {part.percent.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%
                      </span>
                    </button>
                  </li>
                );
              })}
            </ol>
            {folded > 0 && (
              <button
                type="button"
                aria-expanded={all}
                onClick={() => setAll(!all)}
                className={`${BTN_LINK} mt-1 text-sm`}
              >
                {all ? "Ver só as maiores" : `Ver os outros ${folded} (em cinza na rosca)`}
              </button>
            )}
          </div>
        </div>
      )}
      {!comparing && missing && (
        <p className="text-muted mt-3 text-sm">
          {fix.text}{" "}
          <Link
            href={fix.href}
            className="text-brand focus-visible:outline-brand rounded-sm font-semibold underline-offset-2 hover:underline focus-visible:outline-2"
          >
            {fix.label}
          </Link>
        </p>
      )}
    </section>
  );
}

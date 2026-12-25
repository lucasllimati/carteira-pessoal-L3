"use client";

import { moveTab } from "@/lib/tabs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";

import { AnnualTaxPanel } from "./annual-tax";
import { ForeignTaxPanel } from "./foreign-tax";
import { LossUseCard } from "./loss-use-card";
import { MonthlyTaxPanel } from "./monthly-tax";

/** O servidor faz um relatório por pessoa: com outro no ar, espera a vez. */
const loadMonthly = () => whenFree(api.getMonthlyTax);

type Tab = "monthly" | "annual" | "foreign";
const TABS: { value: Tab; label: string }[] = [
  { value: "monthly", label: "Mensal (DARF)" },
  { value: "annual", label: "Declaração (IRPF)" },
  { value: "foreign", label: "Exterior (anual)" },
];

/** Imposto de renda: apuração mensal das vendas e o que vai para a declaração. */
export function TaxView() {
  const { hidden, portfolios } = usePortfolio();
  const main = portfolios.find((item) => item.is_main);
  const monthly = useResource(loadMonthly);
  // ?aba=irpf (link "Ficha do IRPF" da tela do ativo) já abre a declaração.
  const startAnnual = useSearchParams().get("aba") === "irpf";
  const [tab, setTab] = useState<Tab>(startAnnual ? "annual" : "monthly");
  // A declaração só carrega na primeira visita e continua montada depois (trocar de
  // aba não refaz o relatório, que é caro).
  const [annualOpened, setAnnualOpened] = useState(startAnnual);
  const [foreignOpened, setForeignOpened] = useState(false);

  function show(next: Tab) {
    setTab(next);
    if (next === "annual") setAnnualOpened(true);
    if (next === "foreign") setForeignOpened(true);
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Imposto de renda</h1>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <p className="text-muted max-w-prose text-sm">
          Calculado a partir dos seus lançamentos: vendas de ações, FIIs, ETFs e BDRs negociados no
          Brasil, com o day trade em grupo próprio. O exterior tem apuração anual, na aba própria. O
          aluguel de ações também não entra aqui nem no arquivo do contador:{" "}
          <Link href="/aluguel" className="text-brand font-medium underline underline-offset-4">
            veja o que foi lido das notas
          </Link>
          . Confira com um contador; regras podem mudar.
          {portfolios.length > 1 && main && (
            <>
              {" "}
              <strong className="text-ink">
                Sempre da carteira principal ({main.name}), seja qual for a carteira em uso.
              </strong>
            </>
          )}
        </p>
        <div
          role="tablist"
          aria-label="Visão do imposto"
          className="bg-mist inline-flex rounded-full p-1 text-sm font-medium"
        >
          {TABS.map((option) => (
            <button
              key={option.value}
              type="button"
              role="tab"
              aria-selected={tab === option.value}
              tabIndex={tab === option.value ? 0 : -1}
              data-tab={option.value}
              onKeyDown={(event) => {
                const next = moveTab(
                  TABS.map((t) => t.value),
                  tab,
                  event.key,
                );
                if (next === null) return;
                event.preventDefault();
                show(next);
                event.currentTarget.parentElement
                  ?.querySelector<HTMLButtonElement>(`[data-tab="${next}"]`)
                  ?.focus();
              }}
              onClick={() => show(option.value)}
              className={`focus-visible:outline-brand rounded-full px-4 py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 ${
                tab === option.value ? "bg-accent text-on-accent" : "text-muted hover:text-ink"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <div
        hidden={tab !== "monthly"}
        className={tab === "monthly" ? "flex flex-col gap-6" : "hidden"}
      >
        {monthly.state.kind === "loading" && (
          <div role="status" aria-busy="true" className="grid gap-6 lg:grid-cols-12">
            <span className="sr-only">Carregando o imposto…</span>
            <div className="bg-surface h-56 animate-pulse rounded-2xl lg:col-span-7" />
            <div className="bg-surface h-56 animate-pulse rounded-2xl lg:col-span-5" />
            <div className="bg-surface h-72 animate-pulse rounded-2xl lg:col-span-12" />
          </div>
        )}
        {monthly.state.kind === "error" && (
          <LoadError message={monthly.state.message} onRetry={monthly.reload} />
        )}
        {monthly.state.kind === "ready" && (
          <MonthlyTaxPanel
            lossUse={<LossUseCard />}
            data={monthly.state.data}
            hidden={hidden}
            onChanged={monthly.reload}
          />
        )}

        {monthly.state.kind === "ready" && (
          <footer className="text-muted flex flex-col gap-2 text-xs">
            <p>{monthly.state.data.disclaimer}</p>
            <details>
              <summary className="cursor-pointer font-semibold">Fontes das regras</summary>
              <ul className="mt-2 flex flex-col gap-1">
                {monthly.state.data.sources.map((source) => (
                  <li key={source.citation}>
                    <a
                      href={source.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-brand underline-offset-4 hover:underline"
                    >
                      {source.citation}
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          </footer>
        )}
      </div>
      {annualOpened && (
        <div hidden={tab !== "annual"}>
          <AnnualTaxPanel
            hidden={hidden}
            onTab={(next) => {
              show(next);
              window.scrollTo({ top: 0 });
            }}
          />
        </div>
      )}
      {foreignOpened && (
        <div hidden={tab !== "foreign"}>
          <ForeignTaxPanel hidden={hidden} />
        </div>
      )}
    </div>
  );
}

"use client";

import { useMemo, useState } from "react";

import * as api from "@/lib/api";
import type { AssetClass, ClassSlice, PlanItem } from "@/lib/api";
import { CLASS_LABEL, CLASSES_BY_CURRENCY, targetsError, targetsPayload } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, toChartNumber } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";

import { CurrencySwitch } from "./currency-switch";
import { Modal } from "./modal";
import { usePortfolio } from "./portfolio-provider";
import { FIELD, LABEL, PRIMARY, toField } from "./trade-form";

const percent = (value: string) => formatPercent(value).replace("+", "");
const SECONDARY =
  "border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-2 text-sm font-semibold focus-visible:outline-2";

/**
 * Alocação por classe numa moeda: barra com a % atual e um traço na meta (quando há).
 * A diferença aparece em pontos percentuais, com sinal; cor só reforça o texto.
 */
export function ClassAllocation({ slices, hidden }: { slices: ClassSlice[]; hidden: boolean }) {
  const currencies = useMemo(() => [...new Set(slices.map((s) => s.currency))], [slices]);
  const [chosen, setChosen] = useState<CurrencyCode>(currencies[0] ?? "BRL");
  const [dialog, setDialog] = useState<"targets" | "plan" | null>(null);
  const currency = currencies.includes(chosen) ? chosen : (currencies[0] ?? "BRL");
  const rows = slices.filter((s) => s.currency === currency);
  const hasTargets = rows.some((s) => s.target_pct !== null);

  if (rows.length === 0) return null;

  return (
    <section
      aria-labelledby="por-classe"
      className="bg-surface flex flex-col gap-5 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="por-classe" className="font-display text-lg font-semibold">
            Alocação por classe
          </h2>
          <p className="text-muted text-sm">
            {hasTargets ? "O traço marca a sua meta." : "Defina metas para saber onde aportar."}
          </p>
        </div>
        <CurrencySwitch options={currencies} value={currency} onChange={setChosen} tone="surface" />
      </div>
      <ul className="flex flex-col gap-4">
        {rows.map((slice) => (
          <ClassRow key={slice.asset_class} slice={slice} hidden={hidden} />
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => setDialog("targets")} className={SECONDARY}>
          {hasTargets ? "Ajustar metas" : "Definir metas"}
        </button>
        <button
          type="button"
          onClick={() => setDialog("plan")}
          disabled={!hasTargets}
          title={hasTargets ? undefined : "Defina as metas primeiro"}
          className={`${PRIMARY} disabled:cursor-not-allowed`}
        >
          Planejar aporte
        </button>
      </div>
      <Modal
        open={dialog === "targets"}
        onClose={() => setDialog(null)}
        title={`Metas em ${currency === "BRL" ? "reais" : "dólares"}`}
      >
        <TargetsForm currency={currency} slices={rows} onSaved={() => setDialog(null)} />
      </Modal>
      <Modal open={dialog === "plan"} onClose={() => setDialog(null)} title="Planejar aporte">
        <PlanForm currency={currency} hidden={hidden} />
      </Modal>
    </section>
  );
}

function ClassRow({ slice, hidden }: { slice: ClassSlice; hidden: boolean }) {
  const current = toChartNumber(slice.weight_pct);
  const target = slice.target_pct === null ? null : toChartNumber(slice.target_pct);
  const gap = target === null ? null : current - target;
  return (
    <li className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="font-semibold">
          {CLASS_LABEL[slice.asset_class]}
          <span className="text-muted ml-2 font-normal">
            {slice.positions} {slice.positions === 1 ? "ativo" : "ativos"}
          </span>
        </span>
        <span className="tabular-nums">
          {formatMoney(slice.current_value, slice.currency, hidden)}
        </span>
      </div>
      <div className="relative">
        <span aria-hidden="true" className="bg-mist block h-2.5 overflow-hidden rounded-full">
          <span
            className="bg-chart block h-full rounded-full"
            style={{ width: `${Math.min(current, 100)}%` }}
          />
        </span>
        {target !== null && (
          <span
            aria-hidden="true"
            className="bg-ink absolute -top-1 h-4.5 w-0.5 rounded-full"
            style={{ left: `calc(${Math.min(target, 100)}% - 1px)` }}
          />
        )}
      </div>
      <p className="text-muted flex justify-between text-xs tabular-nums">
        <span>
          {percent(slice.weight_pct)} hoje
          {slice.target_pct !== null && `, meta ${percent(slice.target_pct)}`}
        </span>
        {gap !== null && Math.abs(gap) >= 0.05 && (
          <span className={gap > 0 ? "text-accent-ink" : "text-brand"}>
            {gap > 0 ? "acima da meta" : "abaixo da meta"}{" "}
            {Math.abs(gap).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} p.p.
          </span>
        )}
      </p>
    </li>
  );
}

function TargetsForm({
  currency,
  slices,
  onSaved,
}: {
  currency: CurrencyCode;
  slices: ClassSlice[];
  onSaved: () => void;
}) {
  const { refresh } = usePortfolio();
  const classes = CLASSES_BY_CURRENCY[currency];
  const [values, setValues] = useState<Partial<Record<AssetClass, string>>>(() =>
    Object.fromEntries(
      classes.map((c) => {
        const target = slices.find((s) => s.asset_class === c)?.target_pct;
        return [c, target ? toField(target.replace(/\.00$/, "")) : ""];
      }),
    ),
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const problem = targetsError(values);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      await api.setTargets(currency, targetsPayload(values));
      await refresh();
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void save(event)} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        Quanto de cada classe você quer ter, em %. Deixe vazio o que não quer na carteira. A soma
        precisa dar 100%.
      </p>
      <div className="grid grid-cols-2 gap-3">
        {classes.map((assetClass) => (
          <label key={assetClass} className={LABEL}>
            {CLASS_LABEL[assetClass]}
            <span className="relative">
              <input
                inputMode="decimal"
                value={values[assetClass] ?? ""}
                onChange={(event) =>
                  setValues((current) => ({ ...current, [assetClass]: event.target.value }))
                }
                className={`${FIELD} pr-8`}
              />
              <span
                aria-hidden="true"
                className="text-muted absolute top-1/2 right-3 -translate-y-1/2 text-sm"
              >
                %
              </span>
            </span>
          </label>
        ))}
      </div>
      <p role="status" className={`text-sm ${problem ? "text-accent-ink" : "text-brand"}`}>
        {problem ?? "Soma 100%. Pronto para salvar."}
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy || problem !== null} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : "Salvar metas"}
      </button>
    </form>
  );
}

function PlanForm({ currency, hidden }: { currency: CurrencyCode; hidden: boolean }) {
  const { quotes } = usePortfolio();
  const [amount, setAmount] = useState("");
  const [items, setItems] = useState<PlanItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function plan(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (value === null || /^0(\.0*)?$/.test(value)) {
      setError("Informe quanto vai aportar, como 1.000,00.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.planContribution(currency, value, quotes);
      setItems(result.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível calcular.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void plan(event)} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        O aporte vai para as classes que estão abaixo da meta, na proporção do que falta para cada
        uma. Ninguém precisa vender nada.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className={`${LABEL} min-w-40 flex-1`}>
          Quanto vou aportar
          <input
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="1.000,00"
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Calculando…" : "Calcular"}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      {items && (
        <ul
          className="divide-line flex flex-col divide-y"
          aria-label="Sugestão de aporte por classe"
        >
          {items.map((item) => (
            <li
              key={item.asset_class}
              className="flex items-center justify-between gap-3 py-2.5 text-sm"
            >
              <span>
                <span className="font-semibold">{CLASS_LABEL[item.asset_class]}</span>
                <span className="text-muted ml-2 tabular-nums">
                  fica com {percent(item.after_pct)} (meta {percent(item.target_pct)})
                </span>
              </span>
              <span
                className={`font-semibold tabular-nums ${toChartNumber(item.amount) > 0 ? "text-brand" : "text-muted"}`}
              >
                {formatMoney(item.amount, currency, hidden)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}

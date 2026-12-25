"use client";

import Link from "next/link";
import { useCallback, useMemo, useState } from "react";

import { PercentInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { Holding, Position } from "@/lib/api";
import { profileMap, regionAmounts } from "@/lib/distribution";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatShare, toChartNumber } from "@/lib/format";
import { parseRegionTarget, regionSplit, type RegionSplit } from "@/lib/region";

import { LoadError } from "./load-error";
import { FIELD, LABEL, toField } from "./trade-form";
import { CARD, BTN_SECONDARY } from "./ui";
import { useResource } from "./use-resource";

/** Quanto da carteira está no Brasil e no exterior, com a meta que a pessoa escolheu. */
export function RegionTargetCard({
  positions,
  holdings,
  hidden,
}: {
  positions: Position[];
  holdings: Holding[];
  hidden: boolean;
}) {
  const load = useCallback(
    () =>
      Promise.all([
        api.getRegionTarget(),
        api.getAssetProfiles(),
        // Sem cotação a meta ainda pode ser lida e mudada; o cartão explica o que falta.
        api.getPtax().catch((error: unknown) => {
          if (error instanceof api.UnauthorizedError) throw error;
          return { rate: null, date: null };
        }),
      ]),
    [],
  );
  const { state, reload } = useResource(load);
  const target = state.kind === "ready" ? state.data[0].exterior_pct : null;
  const split = useMemo(() => {
    if (state.kind !== "ready") return null;
    const profiles = profileMap(state.data[1]);
    const amounts = (currency: CurrencyCode) =>
      regionAmounts({ currency, positions, holdings, profiles });
    return regionSplit(amounts("BRL"), amounts("USD"), state.data[2].rate, target);
  }, [state, positions, holdings, target]);

  return (
    <section aria-labelledby="regiao-titulo" className={CARD}>
      <div>
        <h2 id="regiao-titulo" className="font-display text-lg font-semibold">
          Brasil e exterior
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Exterior é a região do cadastro de cada ativo: o que está em dólar (convertido pela PTAX
          mais recente) e os BDRs, mesmo comprados em reais. Para um ETF da B3 que investe lá fora,
          escolha a região no{" "}
          <Link
            href="/cadastro"
            className="text-brand font-medium underline-offset-2 hover:underline"
          >
            cadastro dos ativos
          </Link>
          . A reserva fica fora.
        </p>
      </div>
      {state.kind === "loading" && (
        <p role="status" className="text-muted text-sm">
          Carregando a meta…
        </p>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <>
          {split ? (
            <RegionBar split={split} target={target} hidden={hidden} />
          ) : (
            <p className="text-muted text-sm">
              Sem cotação do dólar agora, então não dá para comparar os dois lados. Tente de novo
              mais tarde.
            </p>
          )}
          <RegionTargetForm key={target ?? ""} target={target} onSaved={reload} />
        </>
      )}
    </section>
  );
}

export function RegionBar({
  split,
  target,
  hidden,
}: {
  split: RegionSplit;
  target: string | null;
  hidden: boolean;
}) {
  const sides = [
    { label: "Brasil", pct: split.brasilPct, value: split.brasil },
    { label: "Exterior", pct: split.exteriorPct, value: split.exterior },
  ];
  return (
    <div className="flex flex-col gap-3">
      <dl className="flex flex-wrap gap-x-8 gap-y-2 text-sm">
        {sides.map((side) => (
          <div key={side.label}>
            <dt className="text-muted">{side.label}</dt>
            <dd className="font-semibold tabular-nums">
              {formatShare(side.pct)}{" "}
              <span className="text-muted font-normal">
                {formatMoney(side.value, "BRL", hidden)}
              </span>
            </dd>
          </div>
        ))}
      </dl>
      <div aria-hidden="true" className="relative">
        <span className="bg-mist block h-2.5 overflow-hidden rounded-full">
          <span
            className="bg-chart block h-full rounded-full"
            style={{ width: `${toChartNumber(split.exteriorPct)}%` }}
          />
        </span>
        {target !== null && (
          <span
            className="bg-ink absolute -top-1 h-4.5 w-0.5 rounded-full"
            style={{ left: `calc(${toChartNumber(target)}% - 1px)` }}
          />
        )}
      </div>
      <p className="text-muted text-xs tabular-nums">
        A barra é a parte no exterior
        {target !== null && `, e o traço é a meta ${formatShare(target)}`}.
      </p>
      {split.gap !== null && (
        <p className="text-sm">
          {split.gap.kind === "on_target" ? (
            "Você está na meta."
          ) : (
            <>
              {split.gap.kind === "missing" ? "Faltam " : "O exterior passou da meta em "}
              <span className="font-semibold tabular-nums">
                {formatMoney(split.gap.amount, "BRL", hidden)}
              </span>
              {split.gap.kind === "missing" && " no exterior para chegar à meta"}, com o total de
              hoje.
            </>
          )}
        </p>
      )}
    </div>
  );
}

function RegionTargetForm({
  target,
  onSaved,
}: {
  target: string | null;
  onSaved: () => Promise<void>;
}) {
  const [text, setText] = useState(target === null ? "" : toField(target));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const parsed = parseRegionTarget(text);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (parsed === null) return;
    setBusy(true);
    setError(null);
    try {
      await api.putRegionTarget(parsed.value);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Meta no exterior (%)
          <PercentInput
            value={text}
            placeholder="sem meta"
            aria-invalid={parsed === null || undefined}
            onChange={(event) => setText(event.target.value)}
            className={`${FIELD} w-40`}
          />
        </label>
        <button
          type="submit"
          disabled={busy || parsed === null || parsed.value === target}
          className={BTN_SECONDARY}
        >
          {busy ? "Salvando…" : "Salvar meta"}
        </button>
      </div>
      {parsed === null && <p className="text-loss text-xs">Use um número de 0 a 100.</p>}
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <p className="text-muted text-xs">
        O resto é a meta no Brasil. Deixe vazio para não ter meta.
      </p>
    </form>
  );
}

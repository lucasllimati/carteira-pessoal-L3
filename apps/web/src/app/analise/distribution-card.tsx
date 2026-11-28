"use client";

import { useEffect, useMemo, useState } from "react";

import { DonutChart, sliceColor } from "@/components/charts/donut-chart";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Holding, Position } from "@/lib/api";
import { DIMENSIONS, distribution, type Dimension, type ProfileInfo } from "@/lib/distribution";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";

import { type Drafts, pendingDrafts, ProfileEditor } from "./profile-editor";

/**
 * Distribuição da carteira (plano 2026-11-28-asset-distribution): rosca e lista do valor
 * investido da moeda escolhida, por tipo, ativo, setor, segmento, gestora ou região. O
 * cadastro (setor, segmento, gestora, região) é editado em "Editar cadastro".
 */
export function DistributionCard({
  positions,
  holdings,
  currency,
  hidden,
}: {
  positions: Position[];
  holdings: Holding[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const profiles = useResource(api.getAssetProfiles);
  const [dimension, setDimension] = useState<Dimension>("classe");
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const active = hovered ?? pinned;
  const [editing, setEditing] = useState(false);
  // Rascunho do cadastro: fica aqui (não no modal) para sobreviver a fechar e reabrir.
  const [drafts, setDrafts] = useState<Drafts>({});
  const unsaved =
    profiles.state.kind === "ready" ? pendingDrafts(profiles.state.data, drafts).length : 0;
  useEffect(() => {
    if (unsaved === 0) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);
  const byTicker = useMemo(() => {
    const map: Record<string, ProfileInfo> = {};
    if (profiles.state.kind === "ready") {
      // A região automática da API usa a moeda da posição aberta; aqui só a escolhida vale
      // e o resto sai de `defaultRegion` com a moeda de cada posição (ativo em duas moedas).
      for (const item of profiles.state.data) {
        map[item.ticker] = {
          sector: item.sector,
          segment: item.segment,
          manager: item.manager,
          administrator: item.administrator,
          region: item.region_auto ? undefined : item.region,
        };
      }
    }
    return map;
  }, [profiles.state]);
  const result = useMemo(
    () => distribution({ currency, dimension, positions, holdings, profiles: byTicker }),
    [currency, dimension, positions, holdings, byTicker],
  );
  const needsProfiles = dimension !== "classe" && dimension !== "ativo";
  const waiting = needsProfiles && profiles.state.kind === "loading";
  const missing =
    profiles.state.kind === "ready" &&
    result.slices.some((slice) => slice.label.startsWith("Sem "));
  const dimensionLabel = DIMENSIONS.find((d) => d.id === dimension)?.label ?? "";

  return (
    <section
      aria-labelledby="distribuicao"
      className="bg-surface @container rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="distribuicao" className="font-display text-lg font-semibold">
          Distribuição da carteira
        </h2>
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="text-brand focus-visible:outline-brand rounded-sm text-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2"
        >
          Editar cadastro
        </button>
      </div>
      <p className="text-muted mt-1 text-sm">
        Valor investido: custo dos ativos e saldo informado da renda fixa e outros (sem a reserva).
      </p>
      <div
        role="group"
        aria-label="Agrupar por"
        className="mt-4 flex flex-wrap gap-2 text-sm font-medium"
      >
        {DIMENSIONS.map((option) => (
          <button
            key={option.id}
            type="button"
            aria-pressed={dimension === option.id}
            onClick={() => {
              setDimension(option.id);
              setHovered(null);
              setPinned(null);
            }}
            className="border-line hover:border-muted focus-visible:outline-brand aria-pressed:bg-accent aria-pressed:text-on-accent aria-pressed:border-accent rounded-full border px-3 py-1.5 focus-visible:outline-2"
          >
            {option.label}
          </button>
        ))}
      </div>

      {profiles.state.kind === "error" && needsProfiles && (
        <LoadError message={profiles.state.message} onRetry={profiles.reload} className="mt-4" />
      )}
      {waiting ? (
        <div
          aria-busy="true"
          className="mt-5 grid items-center gap-6 @xl:grid-cols-[16rem_minmax(0,1fr)]"
        >
          <span className="bg-mist mx-auto block aspect-square w-full max-w-[16rem] animate-pulse rounded-full" />
          <span className="sr-only">Carregando o cadastro dos ativos…</span>
        </div>
      ) : result.slices.length === 0 ? (
        <p className="text-muted mt-6 text-sm">Nada investido nesta moeda ainda.</p>
      ) : (
        <div className="mt-5 grid items-center gap-6 @xl:grid-cols-[16rem_minmax(0,1fr)]">
          <DonutChart
            slices={result.slices.map((slice, index) => ({
              key: slice.key,
              label: slice.label,
              percent: slice.percent,
              text: formatMoney(slice.amount, currency, hidden),
              color: sliceColor(index, Boolean(slice.other)),
            }))}
            totalLabel="Investido"
            totalText={formatMoney(result.total, currency, hidden)}
            active={active}
            onActive={setHovered}
            ariaLabel={`Distribuição por ${dimensionLabel.toLowerCase()}: ${result.slices
              .map((s) => `${s.label} ${s.percent.toLocaleString("pt-BR")}%`)
              .join(", ")}`}
          />
          <ol className="flex flex-col gap-1">
            {result.slices.map((slice, index) => (
              <li key={slice.key}>
                <button
                  type="button"
                  aria-pressed={pinned === slice.key}
                  onClick={() => setPinned(pinned === slice.key ? null : slice.key)}
                  onMouseEnter={() => setHovered(slice.key)}
                  onMouseLeave={() => setHovered(null)}
                  onFocus={() => setHovered(slice.key)}
                  onBlur={() => setHovered(null)}
                  className={`focus-visible:outline-brand grid w-full grid-cols-[0.75rem_minmax(0,1fr)_auto_3.5rem] items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm focus-visible:outline-2 ${active === slice.key ? "bg-mist" : ""}`}
                >
                  <span
                    aria-hidden="true"
                    className="size-3 rounded-sm"
                    style={{ background: sliceColor(index, Boolean(slice.other)) }}
                  />
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{slice.label}</span>
                    {slice.members && (
                      <span className="text-muted block truncate text-xs">
                        {slice.members.join(", ")}
                      </span>
                    )}
                  </span>
                  <span className="tabular-nums">
                    {formatMoney(slice.amount, currency, hidden)}
                  </span>
                  <span className="text-muted text-right tabular-nums">
                    {slice.percent.toLocaleString("pt-BR", { minimumFractionDigits: 1 })}%
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      )}
      {unsaved > 0 && !editing && (
        <p className="bg-warn-bg text-warn-ink mt-4 rounded-xl px-3 py-2 text-sm">
          {unsaved === 1
            ? "1 ativo com alteração não salva"
            : `${unsaved} ativos com alterações não salvas`}{" "}
          no cadastro.{" "}
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="focus-visible:outline-brand rounded-sm font-semibold underline focus-visible:outline-2"
          >
            Abrir e salvar
          </button>
        </p>
      )}
      {needsProfiles && missing && (
        <p className="text-muted mt-4 text-sm">
          Falta cadastrar alguns ativos.{" "}
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="text-brand focus-visible:outline-brand rounded-sm font-semibold hover:underline focus-visible:outline-2"
          >
            Completar o cadastro
          </button>
        </p>
      )}
      {currency !== "BRL" && (
        <p className="text-muted mt-4 text-xs">
          Real e dólar ficam separados (a conversão pela PTAX ainda não existe aqui).
        </p>
      )}
      <Modal open={editing} onClose={() => setEditing(false)} title="Cadastro dos ativos" wide>
        <ProfileEditor
          state={profiles.state}
          reload={profiles.reload}
          drafts={drafts}
          setDrafts={setDrafts}
        />
      </Modal>
    </section>
  );
}

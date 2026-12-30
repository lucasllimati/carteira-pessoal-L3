"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { EmptyState } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { useAssetProfiles } from "@/components/use-asset-profiles";
import type { ClassSlice, CustomClass, Holding, Position, TickerTarget } from "@/lib/api";
import { type ClassKey, classKey, classNameOf } from "@/lib/class-key";
import {
  DIMENSIONS,
  distribution,
  distributionBasis,
  profileMap,
  saysSomething,
  sharePercent,
  type Dimension,
} from "@/lib/distribution";
import type { CurrencyCode } from "@/lib/format";
import { count } from "@/lib/plural";
import { targetView } from "@/lib/target-compare";

import { SankeyChart } from "@/components/charts/sankey-chart";
import { Segmented } from "@/components/segmented";
import { classColor } from "@/lib/class-key";
import { formatMoney } from "@/lib/format";
import { sankey, type SankeyMiddle } from "@/lib/sankey";

import { DistributionPanel, type PanelStyle } from "./distribution-panel";
import { BTN_SECONDARY, CHIP } from "@/components/ui";

/** No celular, quantos gráficos aparecem antes do botão. */
const PHONE_PANELS = 2;

/** Visões que não dependem do cadastro dos ativos: aparecem sem esperar por ele. */
const WITHOUT_PROFILE: Dimension[] = ["classe", "corretora", "ativo"];

/**
 * Distribuição da carteira (plano 2026-11-28-asset-distribution): um gráfico por visão (tipo,
 * categoria da pessoa, corretora, ativo, setor, segmento, região, gestora e administrador), lado a lado, com o valor
 * atual da moeda escolhida (a mercado; sem cotação, pelo custo). O filtro de classe vale para
 * todos (ex.: só FIIs), e a visão que não diz nada some (gestora só com ações). O cadastro
 * (setor, segmento, gestora) fica em Posições → Cadastro dos ativos. Ao abrir, a gestora e o
 * administrador dos FIIs vêm sozinhos dos dados abertos da CVM (nada sai do computador); a B3
 * só no clique.
 */
export function DistributionCard({
  positions,
  holdings,
  classSlices,
  tickerTargets,
  currency,
  combined = false,
  hidden,
  custom = [],
}: {
  /** As classes criadas pela pessoa, para a cor de cada uma. */
  custom?: CustomClass[];
  positions: Position[];
  holdings: Holding[];
  /** Totais e metas por classe (`Portfolio.classes`), para comparar o tipo com a meta. */
  classSlices: ClassSlice[];
  /** Metas por ativo dentro da classe (`Portfolio.ticker_targets`). */
  tickerTargets: TickerTarget[];
  currency: CurrencyCode;
  /** "Tudo": as duas moedas somadas em reais, sem meta para comparar. */
  combined?: boolean;
  hidden: boolean;
}) {
  const profiles = useAssetProfiles();
  const [assetClass, setAssetClass] = useState<ClassKey | null>(null);
  const [all, setAll] = useState(false);
  const [look, setLook] = useState<PanelStyle | "diagrama">("rosca");
  const [middle, setMiddle] = useState<SankeyMiddle>("setor");

  const byTicker = useMemo(
    () => (profiles.state.kind === "ready" ? profileMap(profiles.state.data) : {}),
    [profiles.state],
  );
  const names = useMemo(() => {
    // Chave da classe (a criada pela pessoa conta separada da base) e o nome dela.
    const present = new Map<ClassKey, string>();
    for (const p of positions)
      if (p.currency === currency) present.set(classKey(p), classNameOf(p));
    for (const h of holdings) {
      if (h.currency === currency && !h.is_emergency_reserve && !h.closed)
        present.set(classKey(h), classNameOf(h));
    }
    return present;
  }, [positions, holdings, currency]);
  const classes = useMemo(() => [...names.keys()], [names]);
  const chosenClass = assetClass && classes.includes(assetClass) ? assetClass : null;
  const panels = useMemo(
    () =>
      DIMENSIONS.map(({ id, label }) => {
        const result = distribution({
          currency,
          dimension: id,
          positions,
          holdings,
          profiles: byTicker,
          assetClass: chosenClass,
        });
        const target = targetView({
          dimension: id,
          chosenClass,
          classes,
          currency,
          positions,
          holdings,
          classSlices,
          tickerTargets,
          parts: result.parts,
        });
        return { id, label, result, target };
      }),
    [currency, positions, holdings, byTicker, chosenClass, classes, classSlices, tickerTargets],
  );
  const { result: whole } = panels[0];
  const profilesReady = profiles.state.kind === "ready";
  const shown = panels.filter(
    ({ id, result }) =>
      (profilesReady || WITHOUT_PROFILE.includes(id)) &&
      saysSomething(result.parts) &&
      // Com uma classe escolhida, "Tipo" seria sempre 100% dela.
      !(id === "classe" && chosenClass !== null),
  );

  return (
    <section
      aria-labelledby="distribuicao"
      className="bg-surface @container/grade min-w-0 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="distribuicao" className="font-display text-lg font-semibold">
          Distribuição da carteira
        </h2>
        <Link
          href="/cadastro"
          className="text-brand focus-visible:outline-brand rounded-sm text-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2"
        >
          Editar cadastro
        </Link>
      </div>
      <p className="text-muted mt-1 text-sm">
        {distributionBasis(whole)} Renda fixa e outros entram pelo saldo informado, e a reserva fica
        de fora.
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Segmented
          label="Como mostrar a distribuição"
          value={look}
          onChange={setLook}
          options={[
            { value: "rosca", label: "Rosca" },
            { value: "barras", label: "Barras" },
            { value: "faixa", label: "Barra 100%" },
            { value: "diagrama", label: "Diagrama" },
          ]}
        />
        {look === "diagrama" && (
          <Segmented
            label="O meio do diagrama"
            value={middle}
            onChange={setMiddle}
            options={[
              { value: "setor", label: "Por setor" },
              { value: "segmento", label: "Por segmento" },
            ]}
          />
        )}
      </div>
      {classes.length > 1 && (
        <div
          role="group"
          aria-label="Classe, em todos os gráficos"
          className="mt-4 flex flex-wrap items-center gap-2 text-sm"
        >
          <span className="text-muted mr-1">Classe</span>
          {[null, ...classes].map((option) => (
            <button
              key={option ?? "todas"}
              type="button"
              aria-pressed={chosenClass === option}
              onClick={() => setAssetClass(option)}
              className={CHIP}
            >
              {option ? names.get(option) : "Todas"}
            </button>
          ))}
        </div>
      )}

      {whole.parts.length === 0 ? (
        <div className="mt-6">
          <EmptyState action={{ label: "Lançar uma compra", href: "/lancamentos" }}>
            Nada investido nesta moeda ainda.
          </EmptyState>
        </div>
      ) : look === "diagrama" ? (
        <div className="mt-5">
          {hidden ? (
            <p className="bg-mist text-muted rounded-xl p-4 text-sm">
              Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar
              valores&quot;) para ver.
            </p>
          ) : (
            <SankeyChart
              ariaLabel={`Do tipo ao ativo, passando pelo ${middle}`}
              names={["Tipo", middle === "setor" ? "Setor" : "Segmento", "Ativo"]}
              data={sankey(
                { currency, positions, holdings, profiles: byTicker, assetClass: chosenClass },
                middle,
              )}
              textOf={(node) =>
                `${formatMoney(node.amount, currency)} (${sharePercent(node.amount, whole.total).toLocaleString("pt-BR")}%)`
              }
              colorOf={(item) => (item === null ? "var(--cat-other)" : classColor(item, custom))}
            />
          )}
        </div>
      ) : (
        <div className="mt-5 grid items-start gap-4 @4xl/grade:grid-cols-2">
          {/* Outra classe ou moeda: partes diferentes, então o destaque e a lista recomeçam. */}
          {shown.map(({ id, label, result, target }, index) => (
            <div
              key={`${id}-${chosenClass ?? "todas"}-${currency}`}
              className={!all && index >= PHONE_PANELS ? "max-md:hidden md:contents" : "contents"}
            >
              <DistributionPanel
                dimension={id}
                title={label}
                result={result}
                target={target}
                currency={currency}
                hidden={hidden}
                look={look}
              />
            </div>
          ))}
          {!all && shown.length > PHONE_PANELS && (
            <button
              type="button"
              onClick={() => setAll(true)}
              className={`${BTN_SECONDARY} justify-self-center md:hidden`}
            >
              Ver mais {count(shown.length - PHONE_PANELS, "gráfico", "gráficos")}
            </button>
          )}
          {profiles.state.kind === "loading" && (
            <div role="status" className="bg-mist h-64 animate-pulse rounded-xl">
              <span className="sr-only">Carregando o cadastro dos ativos…</span>
            </div>
          )}
        </div>
      )}
      {profiles.state.kind === "error" && (
        <LoadError message={profiles.state.message} onRetry={profiles.reload} className="mt-4" />
      )}
      {combined && (
        <p className="text-muted mt-4 text-xs">
          Reais e dólares têm metas separadas: para comparar com o peso-alvo, escolha uma das duas
          no filtro do alto da tela.
        </p>
      )}
    </section>
  );
}

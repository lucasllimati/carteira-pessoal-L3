"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { AssetLink } from "@/components/asset-link";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import {
  type Facts,
  type Indicator,
  loadFacts,
  peersOf,
  placesOf,
  usedIndicators,
} from "@/lib/indicators";

const loadWatched = () => api.getWatchlist(false);

/**
 * Os indicadores do ativo e o lugar dele entre os do mesmo tipo, da carteira e acompanhados.
 * Tocar num indicador abre a lista completa. Só com as cotações: os códigos vão ao Yahoo.
 */
export function AssetRankCard({ code }: { code: string }) {
  const { data, quotes } = usePortfolio();
  const watched = useResource(loadWatched).state;
  if (!quotes || !data || watched.kind !== "ready") return null;
  const peers = peersOf(code, data.positions, watched.data.items);
  if (!peers) return null;
  return (
    <section aria-labelledby="indicadores" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="indicadores" className={CARD_TITLE}>
            Indicadores e colocação
          </h2>
          <p className={SUBTITLE}>
            Entre os seus de {CLASS_LABEL[peers.kind]}, da carteira e acompanhados, em 12 meses.
            Toque num deles para ver a lista. 1º não quer dizer melhor.
          </p>
        </div>
        <Link
          href={`/analise/comparar?ativos=${peers.codes.slice(0, 5).map(encodeURIComponent).join()}`}
          className={BTN_LINK}
        >
          Comparar lado a lado
        </Link>
      </div>
      <Ranked key={peers.codes.join()} code={code} codes={peers.codes} />
    </section>
  );
}

function Ranked({ code, codes }: { code: string; codes: string[] }) {
  const asked = codes.join();
  const load = useCallback(() => loadFacts(asked.split(",")), [asked]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading")
    return <Pulse label="Lendo os indicadores…" className="bg-mist h-32 rounded-xl" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <RankTiles code={code} facts={state.data.facts} />;
}

export function RankTiles({ code, facts }: { code: string; facts: Facts[] }) {
  const [open, setOpen] = useState<Indicator | null>(null);
  const own = facts.filter((f) => f.code === code);
  const shown = usedIndicators(own);
  if (shown.length === 0)
    return <p className="text-muted text-sm">O Yahoo não tem preço para {code} agora.</p>;
  return (
    <>
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
        {shown.map((indicator) => {
          const places = placesOf(facts, indicator);
          const mine = places.find((p) => p.code === code);
          if (!mine) return null;
          return (
            <li key={indicator.key}>
              <button
                type="button"
                onClick={() => setOpen(indicator)}
                className="bg-mist hover:bg-line/60 focus-visible:outline-brand flex h-full w-full flex-col gap-0.5 rounded-xl p-3 text-left focus-visible:outline-2"
              >
                <span className="text-muted text-xs">{indicator.label}</span>
                <span className="text-lg font-semibold tabular-nums">
                  {indicator.text(mine.value)}
                </span>
                <span className="text-muted text-xs">
                  {places.length > 1 ? `${mine.place}º de ${places.length}` : "Só ele tem o dado"}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <Modal open={open !== null} onClose={() => setOpen(null)} title={open?.label ?? ""}>
        {open && <RankList indicator={open} facts={facts} code={code} />}
      </Modal>
    </>
  );
}

export function RankList({
  indicator,
  facts,
  code,
}: {
  indicator: Indicator;
  facts: Facts[];
  code: string;
}) {
  const places = placesOf(facts, indicator);
  const without = facts.filter((f) => f.values[indicator.key] === null).map((f) => f.code);
  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-muted">{indicator.hint}.</p>
      <ol className="divide-line divide-y">
        {places.map((row) => (
          <li
            key={row.code}
            aria-current={row.code === code ? "true" : undefined}
            className={`flex items-center gap-3 px-2 py-2.5 ${row.code === code ? "bg-mist rounded-lg font-semibold" : ""}`}
          >
            <span className="text-muted w-8 tabular-nums">{row.place}º</span>
            <span className="flex-1">
              <AssetLink ticker={row.code} />
            </span>
            <span className="tabular-nums">{indicator.text(row.value)}</span>
          </li>
        ))}
      </ol>
      {without.length > 0 && (
        <p className="text-muted text-xs">Sem o dado: {without.join(", ")}.</p>
      )}
    </div>
  );
}

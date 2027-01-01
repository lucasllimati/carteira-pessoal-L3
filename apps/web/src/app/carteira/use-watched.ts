"use client";

import { useCallback, useMemo } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import type { WatchedAsset } from "@/lib/class-boxes";
import type { CurrencyCode } from "@/lib/format";
import { notHeld } from "@/lib/what-if";
import { whenFree } from "@/lib/when-free";

const BATCH = 10;

/** O último ano de cada acompanhado, na moeda dele, um pedido por vez. */
async function loadSides(asked: string): Promise<NonNullable<WatchedAsset["side"]>[]> {
  const found: NonNullable<WatchedAsset["side"]>[] = [];
  for (const part of asked === "" ? [] : asked.split(";")) {
    const [currency, list] = part.split(":") as [CurrencyCode, string];
    const codes = list.split(",");
    for (let from = 0; from < codes.length; from += BATCH) {
      const batch = codes.slice(from, from + BATCH);
      const { days, items } = await whenFree(() => api.getSideBySide(batch, currency, 1));
      found.push(...items.map((item) => ({ ...item, dates: days })));
    }
  }
  return found;
}

/**
 * Os ativos que a pessoa segue sem ter, com preço e desempenho de 12 meses. `positions`: a
 * carteira inteira (`null` enquanto carrega); quem já está nela sai daqui.
 */
export function useWatched(positions: readonly Position[] | null, quotes: boolean) {
  const ready = positions !== null;
  const { state, reload } = useResource(
    useCallback(
      () => (ready ? api.getWatchlist(quotes).then((list) => list.items) : Promise.resolve([])),
      [ready, quotes],
    ),
  );
  const items = useMemo(
    () => (state.kind === "ready" ? notHeld(state.data, positions ?? []) : []),
    [state, positions],
  );
  const asked = !quotes
    ? ""
    : (["BRL", "USD"] as const)
        .map((money) => ({
          money,
          codes: items.filter((i) => i.currency === money).map((i) => i.ticker),
        }))
        .filter(({ codes }) => codes.length > 0)
        .map(({ money, codes }) => `${money}:${codes.join(",")}`)
        .join(";");
  const sides = useResource(useCallback(() => loadSides(asked), [asked]));
  // Setor e segmento são um a mais: sem eles, a linha só fica sem essa parte.
  const some = items.length > 0;
  const profiles = useResource(
    useCallback(
      () => (some ? whenFree(() => api.getAssetProfiles()) : Promise.resolve([])),
      [some],
    ),
  );
  const watched = useMemo<WatchedAsset[]>(() => {
    const places = new Map(
      (profiles.state.kind === "ready" ? profiles.state.data : []).map((p) => [p.ticker, p]),
    );
    const found = new Map(
      (sides.state.kind === "ready" ? sides.state.data : []).map((side) => [side.code, side]),
    );
    return items.map((item) => ({
      item,
      side: found.get(item.ticker) ?? null,
      profile: places.get(item.ticker) ?? null,
    }));
  }, [items, sides.state, profiles.state]);
  return {
    watched,
    items,
    reload,
    error: state.kind === "error" ? state.message : null,
    loading: asked !== "" && sides.state.kind === "loading",
    sidesFailed: sides.state.kind === "error" ? sides.reload : null,
  };
}

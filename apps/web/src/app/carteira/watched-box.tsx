"use client";

import { useCallback, useState } from "react";

import { AssetLink } from "@/components/asset-link";
import { Pulse } from "@/components/card";
import { SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { BTN_LINK, BTN_SECONDARY } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import { WatchModal } from "@/components/watch-form";
import { WhatIfButton } from "@/components/what-if-modal";
import * as api from "@/lib/api";
import type { ClassSlice, Position, SideAsset, WatchItem } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatPrice, formatShare } from "@/lib/format";
import { count } from "@/lib/plural";
import { notHeld } from "@/lib/what-if";
import { whenFree } from "@/lib/when-free";

const BATCH = 10;

/** Cada acompanhado na moeda dele, um pedido por vez. */
async function loadSides(asked: string): Promise<SideAsset[]> {
  const found: SideAsset[] = [];
  for (const part of asked === "" ? [] : asked.split(";")) {
    const [currency, list] = part.split(":") as [CurrencyCode, string];
    const codes = list.split(",");
    for (let from = 0; from < codes.length; from += BATCH) {
      const batch = codes.slice(from, from + BATCH);
      found.push(...(await whenFree(() => api.getSideBySide(batch, currency, 1))).items);
    }
  }
  return found;
}

/**
 * "Acompanhando", no fim de Posições: os ativos que a pessoa segue sem ter, em cinza, com preço,
 * desempenho e proventos de 12 meses. Não entram em nenhuma soma da tela.
 */
export function WatchedBox({
  positions,
  classes,
  currency,
  hidden,
  quotes,
}: {
  /** Já na moeda da tela, para "Ver na minha carteira". */
  positions: Position[];
  classes: ClassSlice[];
  currency: CurrencyCode;
  hidden: boolean;
  quotes: boolean;
}) {
  const load = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const { state, reload } = useResource(load);
  const [editing, setEditing] = useState<WatchItem | "new" | null>(null);
  const items = state.kind === "ready" ? notHeld(state.data.items, positions) : [];
  const asked = quotes
    ? (["BRL", "USD"] as const)
        .map((money) => [money, items.filter((i) => i.currency === money).map((i) => i.ticker)])
        .filter(([, codes]) => codes.length > 0)
        .map(([money, codes]) => `${String(money)}:${String(codes)}`)
        .join(";")
    : "";
  const sides = useResource(useCallback(() => loadSides(asked), [asked]));
  const found = sides.state.kind === "ready" ? sides.state.data : [];
  return (
    <section
      aria-labelledby="acompanhando"
      className="border-line flex min-w-0 flex-col gap-3 rounded-2xl border border-dashed p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="acompanhando" className="font-display text-muted text-lg font-semibold">
            Acompanhando
          </h2>
          <p className="text-muted text-sm">
            {items.length === 0
              ? "Siga um ativo antes de comprar: preço, desempenho e proventos, sem entrar nas somas."
              : `${count(items.length, "ativo")} que você segue sem ter. Não entram em nenhuma soma.`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <WhatIfButton
            watch={items}
            positions={positions}
            classes={classes}
            currency={currency}
            hidden={hidden}
          />
          <button type="button" onClick={() => setEditing("new")} className={BTN_SECONDARY}>
            Acompanhar um ativo
          </button>
        </div>
      </div>
      {state.kind === "loading" && (
        <Pulse label="Carregando os acompanhados…" className="bg-mist h-16 rounded-xl" />
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {items.length > 0 && (
        <ul className="divide-line divide-y" aria-label="Ativos acompanhados">
          {items.map((item) => (
            <WatchedRow
              key={item.ticker}
              item={item}
              side={found.find((s) => s.code === item.ticker) ?? null}
              loading={asked !== "" && sides.state.kind === "loading"}
              onEdit={() => setEditing(item)}
            />
          ))}
        </ul>
      )}
      {items.length > 0 && !quotes && (
        <p className="text-muted text-xs">Ligue as cotações para ver o preço e o desempenho.</p>
      )}
      {sides.state.kind === "error" && (
        <LoadError
          message={`Não deu para carregar o desempenho. ${sides.state.message}`}
          onRetry={sides.reload}
        />
      )}
      <WatchModal
        open={editing !== null}
        editing={editing === "new" ? null : editing}
        onClose={() => setEditing(null)}
        onSaved={reload}
      />
    </section>
  );
}

export function WatchedRow({
  item,
  side,
  loading,
  onEdit,
}: {
  item: WatchItem;
  side: SideAsset | null;
  loading: boolean;
  onEdit: () => void;
}) {
  const price = item.market_price ?? side?.last_close ?? null;
  const facts: [string, React.ReactNode][] = [
    ["Preço", price === null ? null : formatPrice(price, item.currency)],
    ["Em 12 meses", side?.price_total == null ? null : <SignedPercent value={side.price_total} />],
    [
      "Proventos em 12 meses",
      side?.paid_12m == null ? null : `${formatPrice(side.paid_12m, item.currency)} por cota`,
    ],
    ["Yield", side?.yield_pct == null ? null : formatShare(side.yield_pct)],
  ];
  return (
    <li className="text-muted grid grid-cols-2 items-center gap-x-4 gap-y-2 py-3 text-sm sm:grid-cols-[minmax(0,1.3fr)_repeat(4,minmax(0,1fr))_auto]">
      <span className="min-w-0">
        <span className="font-semibold">
          <AssetLink ticker={item.ticker} />
        </span>
        <span className="block truncate text-xs">{item.note ?? CLASS_LABEL[item.asset_class]}</span>
      </span>
      {/* No celular, o botão fica ao lado do nome e os números embaixo. */}
      <button
        type="button"
        onClick={onEdit}
        aria-label={`Editar ${item.ticker}`}
        className={`${BTN_LINK} justify-self-end sm:order-last`}
      >
        Editar
      </button>
      {facts.map(([label, value]) => (
        <span key={label} className="min-w-0 sm:text-right">
          <span className="block text-xs">{label}</span>
          <span className="tabular-nums">{value ?? (loading ? "…" : "—")}</span>
        </span>
      ))}
    </li>
  );
}

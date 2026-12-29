"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { SearchIcon } from "@/components/icons";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { FIELD } from "@/components/trade-form";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { type Destination, filterDestinations } from "@/lib/go-to";
import { askEntries } from "@/lib/open-entries";
import { loadSearchBase, MIN_QUERY, type SearchBase, searchBase } from "@/lib/search-all";

/**
 * Botão "Ir para..." (atalho Ctrl/⌘ + K): acha uma tela, um ativo da carteira ou um lançamento.
 * Os dados são lidos uma vez por abertura, só quando a pessoa digita, e a busca é no navegador.
 */
export function GoTo({ items }: { items: Destination[] }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const { hidden } = usePortfolio();
  const [base, setBase] = useState<SearchBase | "loading" | null>(null);
  const found = useMemo(() => filterDestinations(items, query), [items, query]);
  const more = useMemo(
    () => searchBase(base === null || base === "loading" ? NOTHING : base, query),
    [base, query],
  );
  const searching = base === "loading" && query.trim().length >= MIN_QUERY;

  function type(text: string) {
    setQuery(text);
    if (base === null && text.trim().length >= MIN_QUERY) {
      setBase("loading");
      void loadSearchBase(todayIso()).then(setBase);
    }
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function close() {
    setOpen(false);
    setQuery("");
    setBase(null); // na próxima abertura, lê de novo
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Ir para uma tela"
        className="border-line bg-surface hover:bg-mist focus-visible:outline-brand flex items-center gap-2 rounded-full border px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        <SearchIcon className="size-4" />
        <span aria-hidden="true" className="hidden sm:inline">
          Ir para…
        </span>
      </button>
      <Modal open={open} onClose={close} title="Ir para">
        <input
          autoFocus
          value={query}
          onChange={(event) => type(event.target.value)}
          placeholder="Tela, ativo ou lançamento"
          aria-label="Tela, ativo ou lançamento"
          className={FIELD}
        />
        <p role="status" className="text-muted text-sm empty:hidden">
          {searching
            ? "Procurando ativos e lançamentos…"
            : found.length + more.assets.length + more.entries.length === 0
              ? "Nada com esse nome."
              : ""}
        </p>
        <div className="flex max-h-[50dvh] flex-col gap-3 overflow-y-auto">
          <Results title={query.trim() ? "Telas" : null}>
            {found.map((item) => (
              <Link key={item.href} href={item.href} onClick={close} className={ITEM}>
                {item.label}
              </Link>
            ))}
          </Results>
          <Results title="Ativos">
            {more.assets.map((asset) => (
              <Link
                key={asset.ticker}
                href={`/ativo?codigo=${encodeURIComponent(asset.ticker)}`}
                onClick={close}
                className={ITEM}
              >
                {asset.ticker}
                {asset.name && <span className="text-muted font-normal"> · {asset.name}</span>}
              </Link>
            ))}
          </Results>
          <Results title="Lançamentos">
            {more.entries.map((entry) => (
              <Link
                key={entry.id}
                href="/financas?aba=lancamentos"
                onClick={() => {
                  askEntries({ month: entry.posted_on.slice(0, 7), search: entryOf(entry).name });
                  close();
                }}
                className={ITEM}
              >
                <span className="break-words">{entryOf(entry).name}</span>
                <span className="text-muted block font-normal tabular-nums">
                  {formatDate(entry.posted_on)} ·{" "}
                  {formatMoney(entry.amount, entry.currency, hidden)}
                </span>
              </Link>
            ))}
          </Results>
        </div>
      </Modal>
    </>
  );
}

const NOTHING: SearchBase = { assets: [], entries: [] };
const ITEM =
  "hover:bg-mist focus-visible:outline-brand block rounded-xl px-3 py-2.5 text-sm font-medium focus-visible:outline-2 focus-visible:-outline-offset-2";

function Results({ title, children }: { title: string | null; children: React.ReactNode[] }) {
  if (children.length === 0) return null;
  return (
    <section aria-label={title ?? "Telas"}>
      {title && <h3 className="text-muted px-3 text-xs font-semibold">{title}</h3>}
      <ul>
        {children.map((child, index) => (
          <li key={index}>{child}</li>
        ))}
      </ul>
    </section>
  );
}

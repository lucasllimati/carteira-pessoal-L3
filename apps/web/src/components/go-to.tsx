"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { SearchIcon } from "@/components/icons";
import { Modal } from "@/components/modal";
import { FIELD } from "@/components/trade-form";
import { filterDestinations, type Destination } from "@/lib/go-to";

/** Botão "Ir para..." (atalho Ctrl/⌘ + K): acha uma tela pelo nome, em qualquer largura. */
export function GoTo({ items }: { items: Destination[] }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const found = useMemo(() => filterDestinations(items, query), [items, query]);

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
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Digite o nome da tela"
          aria-label="Nome da tela"
          className={FIELD}
        />
        {found.length === 0 ? (
          <p className="text-muted text-sm">Nenhuma tela com esse nome.</p>
        ) : (
          <ul className="flex max-h-[50dvh] flex-col overflow-y-auto">
            {found.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={close}
                  className="hover:bg-mist focus-visible:outline-brand block rounded-xl px-3 py-2.5 text-sm font-medium focus-visible:outline-2"
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Modal>
    </>
  );
}

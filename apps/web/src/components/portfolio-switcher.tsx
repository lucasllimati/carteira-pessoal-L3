"use client";

import Link from "next/link";
import { useId, useState } from "react";

import * as api from "@/lib/api";

import { WalletIcon } from "./icons";
import { Modal } from "./modal";
import { usePortfolio } from "./portfolio-provider";

function assetsLabel(count: number): string {
  if (count === 0) return "Sem ativos";
  return count === 1 ? "1 ativo" : `${count} ativos`;
}

/**
 * Botão do topo com a carteira em uso. Abre a lista para trocar (a principal é a do
 * imposto), criar uma carteira nova e ir para "Gerenciar carteiras".
 */
export function PortfolioSwitcher() {
  const { portfolios, activePortfolio, switchPortfolio, refreshPortfolios } = usePortfolio();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  if (!activePortfolio) return null;

  async function choose(portfolioId: string) {
    setOpen(false);
    if (portfolioId !== activePortfolio?.id) await switchPortfolio(portfolioId);
  }

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createPortfolio(name);
      await refreshPortfolios();
      setName("");
      setOpen(false);
      await switchPortfolio(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível criar a carteira.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-haspopup="dialog"
        aria-label={`Carteira em uso: ${activePortfolio.name}. Trocar de carteira`}
        className="border-line bg-surface hover:bg-mist focus-visible:outline-brand flex max-w-[8rem] items-center gap-2 rounded-full border px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 sm:max-w-[16rem]"
      >
        <WalletIcon className="size-4 shrink-0" />
        {/* No celular, com uma carteira só, o nome não ajuda e tira espaço do título. */}
        <span className={`truncate ${portfolios.length > 1 ? "" : "hidden sm:inline"}`}>
          {activePortfolio.name}
        </span>
        <span aria-hidden="true" className="text-muted text-xs">
          ▾
        </span>
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Suas carteiras">
        <p className="text-muted -mt-1 mb-3 text-sm">
          A principal é a do imposto de renda e da reserva. As outras servem para acompanhar e
          simular.
        </p>
        <ul className="flex flex-col gap-1.5">
          {portfolios.map((item) => {
            const current = item.id === activePortfolio.id;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  aria-pressed={current}
                  onClick={() => void choose(item.id)}
                  className={`focus-visible:outline-brand flex w-full items-center justify-between gap-3 rounded-xl border px-3 py-3 text-left focus-visible:outline-2 ${
                    current ? "border-brand bg-mist" : "border-line hover:bg-mist"
                  }`}
                >
                  <span className="min-w-0">
                    <span className="block truncate font-semibold">{item.name}</span>
                    <span className="text-muted block text-xs">
                      {assetsLabel(item.assets)}
                      {item.is_main ? " · Principal (imposto)" : ""}
                    </span>
                  </span>
                  {current && (
                    <span className="text-brand shrink-0 text-xs font-semibold">Em uso</span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
        <form onSubmit={(event) => void create(event)} className="mt-4 flex flex-col gap-2">
          <label htmlFor={`${id}-name`} className="text-sm font-medium">
            Nova carteira
          </label>
          <div className="flex gap-2">
            <input
              id={`${id}-name`}
              value={name}
              maxLength={60}
              placeholder="Ex.: Dividendos, Simulação"
              onChange={(event) => setName(event.target.value)}
              className="border-line bg-bg focus-visible:outline-brand min-w-0 flex-1 rounded-xl border px-3 py-2 text-base focus-visible:outline-2 sm:text-sm"
            />
            <button
              type="submit"
              disabled={!name.trim() || busy}
              className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand shrink-0 rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
            >
              {busy ? "Criando…" : "Criar"}
            </button>
          </div>
          {error && (
            <p role="alert" className="text-loss text-sm">
              {error}
            </p>
          )}
        </form>
        <Link
          href="/carteiras"
          onClick={() => setOpen(false)}
          className="text-brand mt-4 inline-block text-sm font-medium underline underline-offset-2"
        >
          Gerenciar carteiras
        </Link>
      </Modal>
    </>
  );
}

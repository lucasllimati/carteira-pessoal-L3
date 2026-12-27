"use client";

import { usePathname } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { buildPending, loadPending, type PendingData } from "@/app/pendencias/load";
import * as api from "@/lib/api";
import { pendingBadge, pendingCount } from "@/lib/pending";
import { count } from "@/lib/plural";

import { useDarfAttention } from "./darf-attention";
import { usePortfolio } from "./portfolio-provider";

/** Espera a tela aberta terminar de ler antes de juntar as pendências. */
const WAIT_MS = 4000;

type Shared = { found: number | null; publish: (scope: string, data: PendingData) => void };
const PendingContext = createContext<Shared>({ found: null, publish: () => {} });

const scopeOf = (portfolio: string | null, quotes: boolean, email: string) =>
  `${portfolio ?? ""}|${quotes}|${email}`;

/**
 * O número de pendências do menu, lido uma vez para a moldura inteira: um pouco depois de
 * abrir o app e quando Finanças, os lançamentos ou o imposto mudam. Na tela Pendências quem
 * lê é ela, e o número vem junto. Se a leitura falhar, fica o último.
 */
export function PendingAttentionProvider({ children }: { children: React.ReactNode }) {
  const { data, quotes, session, offline, activePortfolioId } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const scope = scopeOf(activePortfolioId, quotes, email);
  const onScreen = usePathname() === "/pendencias";
  const darf = useDarfAttention();
  const [kept, setKept] = useState<{ scope: string; data: PendingData } | null>(null);
  const latest = useRef(0);
  const stale = useRef(true);

  const publish = useCallback((of: string, found: PendingData) => {
    latest.current += 1; // uma leitura mais antiga, ainda no caminho, não vale mais
    stale.current = false;
    setKept({ scope: of, data: found });
  }, []);

  useEffect(() => {
    stale.current = true;
  }, [scope]);

  useEffect(() => {
    if (offline || email === "") return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const read = async () => {
      const request = ++latest.current;
      try {
        const found = await loadPending(quotes, email);
        if (request === latest.current) publish(scope, found);
      } catch {
        // Sessão expirada ou servidor ocupado: a tela aberta é quem avisa.
      }
    };
    const later = () => {
      stale.current = true;
      if (onScreen) return;
      clearTimeout(timer);
      timer = setTimeout(() => void read(), WAIT_MS);
    };
    if (stale.current) later();
    const events = [api.FINANCE_CHANGED_EVENT, api.LEDGER_CHANGED_EVENT, api.TAX_CHANGED_EVENT];
    for (const name of events) window.addEventListener(name, later);
    return () => {
      clearTimeout(timer);
      for (const name of events) window.removeEventListener(name, later);
    };
  }, [scope, quotes, email, offline, onScreen, publish]);

  const found = useMemo(() => {
    if (kept === null || kept.scope !== scope) return null;
    const darfs = darf ? [...darf.past, ...darf.upcoming] : [];
    return pendingCount(
      buildPending(kept.data, { darfs, data, quotes, hidden: false, now: new Date() }),
    );
  }, [kept, scope, darf, data, quotes]);
  const shared = useMemo(() => ({ found, publish }), [found, publish]);
  return <PendingContext.Provider value={shared}>{children}</PendingContext.Provider>;
}

/** A tela Pendências acabou de ler: o menu usa o mesmo resultado. */
export function usePublishPending() {
  const { publish } = useContext(PendingContext);
  return useCallback(
    (portfolio: string | null, quotes: boolean, email: string, data: PendingData) =>
      publish(scopeOf(portfolio, quotes, email), data),
    [publish],
  );
}

/** Quantas pendências esperam a pessoa; sem nenhuma (ou ainda lendo), o `fallback`. */
export function PendingMenuBadge({ fallback = null }: { fallback?: React.ReactNode }) {
  const { found } = useContext(PendingContext);
  return <PendingBadge total={found} fallback={fallback} />;
}

export function PendingBadge({
  total,
  fallback = null,
}: {
  total: number | null;
  fallback?: React.ReactNode;
}) {
  if (total === null || total === 0) return fallback;
  return (
    <span className="bg-warn-bg text-warn-ink grid min-w-[1.125rem] place-items-center rounded-full px-1 text-xs font-semibold tabular-nums">
      <span aria-hidden="true">{pendingBadge(total)}</span>
      <span className="sr-only">{count(total, "pendência")}</span>
    </span>
  );
}

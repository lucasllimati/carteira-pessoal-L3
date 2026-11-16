"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import * as api from "@/lib/api";
import type { Account, ImportResult, ImportSummary, Portfolio } from "@/lib/api";

type Session =
  { kind: "checking" } | { kind: "anonymous" } | { kind: "signed-in"; account: Account };

type Status =
  { kind: "idle" } | { kind: "loading"; message: string } | { kind: "error"; message: string };

type PortfolioContextValue = {
  session: Session;
  status: Status;
  /** Carteira salva do usuário logado (null até carregar). */
  data: Portfolio | null;
  imports: ImportSummary[];
  lastImport: ImportResult | null;
  hidden: boolean;
  quotes: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  importFile: (file: File) => Promise<void>;
  undoImport: (id: string) => Promise<void>;
  setQuotes: (enabled: boolean) => void;
  toggleHidden: () => void;
};

const PortfolioContext = createContext<PortfolioContextValue | null>(null);

// Só preferências de interface ficam no navegador; os dados vêm da API a cada visita.
const QUOTES_KEY = "carteira:quotes-opt-in";
const HIDDEN_KEY = "carteira:hide-values";

function readFlag(key: string): boolean {
  try {
    return window.localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
}

function writeFlag(key: string, value: boolean): void {
  try {
    window.localStorage.setItem(key, value ? "1" : "0");
  } catch {
    // armazenamento bloqueado: a preferência só não é lembrada
  }
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Erro inesperado.";
}

export function PortfolioProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session>({ kind: "checking" });
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [data, setData] = useState<Portfolio | null>(null);
  const [imports, setImports] = useState<ImportSummary[]>([]);
  const [lastImport, setLastImport] = useState<ImportResult | null>(null);
  const [hidden, setHidden] = useState(false);
  const [quotes, setQuotesState] = useState(false);

  const handleError = useCallback((error: unknown) => {
    if (error instanceof api.UnauthorizedError) {
      setSession({ kind: "anonymous" });
      setData(null);
      setImports([]);
      return;
    }
    setStatus({ kind: "error", message: messageOf(error) });
  }, []);

  const reload = useCallback(
    async (withQuotes: boolean) => {
      setStatus({
        kind: "loading",
        message: withQuotes ? "Carregando a carteira e as cotações…" : "Carregando a carteira…",
      });
      try {
        const [portfolio, history] = await Promise.all([
          api.getPortfolio(withQuotes),
          api.listImports(),
        ]);
        setData(portfolio);
        setImports(history);
        setStatus({ kind: "idle" });
      } catch (error) {
        handleError(error);
      }
    },
    [handleError],
  );

  useEffect(() => {
    const withQuotes = readFlag(QUOTES_KEY);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- preferências lidas após montar (evita divergência com o HTML do servidor)
    setHidden(readFlag(HIDDEN_KEY));
    setQuotesState(withQuotes);
    api
      .me()
      .then((account) => {
        setSession({ kind: "signed-in", account });
        return reload(withQuotes);
      })
      .catch((error: unknown) => {
        if (error instanceof api.UnauthorizedError) setSession({ kind: "anonymous" });
        else {
          setSession({ kind: "anonymous" });
          setStatus({ kind: "error", message: messageOf(error) });
        }
      });
  }, [reload]);

  const enter = useCallback(
    async (action: typeof api.login, email: string, password: string) => {
      const account = await action(email, password);
      setSession({ kind: "signed-in", account });
      setStatus({ kind: "idle" });
      await reload(quotes);
    },
    [quotes, reload],
  );

  const value = useMemo<PortfolioContextValue>(
    () => ({
      session,
      status,
      data,
      imports,
      lastImport,
      hidden,
      quotes,
      signIn: (email, password) => enter(api.login, email, password),
      signUp: (email, password) => enter(api.register, email, password),
      signOut: async () => {
        try {
          await api.logout();
        } finally {
          setSession({ kind: "anonymous" });
          setData(null);
          setImports([]);
          setLastImport(null);
        }
      },
      importFile: async (file) => {
        setStatus({ kind: "loading", message: `Importando ${file.name}…` });
        try {
          setLastImport(await api.importFile(file));
          await reload(quotes);
        } catch (error) {
          handleError(error);
        }
      },
      undoImport: async (id) => {
        setStatus({ kind: "loading", message: "Desfazendo a importação…" });
        try {
          await api.deleteImport(id);
          setLastImport(null);
          await reload(quotes);
        } catch (error) {
          handleError(error);
        }
      },
      setQuotes: (enabled) => {
        setQuotesState(enabled);
        writeFlag(QUOTES_KEY, enabled);
        void reload(enabled);
      },
      toggleHidden: () =>
        setHidden((current) => {
          writeFlag(HIDDEN_KEY, !current);
          return !current;
        }),
    }),
    [session, status, data, imports, lastImport, hidden, quotes, enter, reload, handleError],
  );

  return <PortfolioContext.Provider value={value}>{children}</PortfolioContext.Provider>;
}

export function usePortfolio(): PortfolioContextValue {
  const context = useContext(PortfolioContext);
  if (!context) throw new Error("usePortfolio precisa estar dentro de PortfolioProvider");
  return context;
}

"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { ApiError, type PortfolioPreview, previewPortfolio } from "@/lib/api";

type Status =
  | { kind: "empty" }
  | { kind: "loading"; fileName: string }
  | { kind: "error"; message: string }
  | { kind: "ready"; fileName: string; data: PortfolioPreview };

type PortfolioContextValue = {
  status: Status;
  /** Último resultado válido, mantido durante um novo envio ou erro. */
  data: PortfolioPreview | null;
  fileName: string | null;
  hidden: boolean;
  quotes: boolean;
  importFile: (file: File) => Promise<void>;
  setQuotes: (enabled: boolean) => void;
  toggleHidden: () => void;
};

const PortfolioContext = createContext<PortfolioContextValue | null>(null);

// Só preferências de interface ficam no navegador; os dados da carteira ficam em memória.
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

export function PortfolioProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>({ kind: "empty" });
  const [data, setData] = useState<PortfolioPreview | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [hidden, setHidden] = useState(false);
  const [quotes, setQuotesState] = useState(false);
  const lastFile = useRef<File | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- preferências lidas após montar (evita divergência com o HTML do servidor)
    setHidden(readFlag(HIDDEN_KEY));
    setQuotesState(readFlag(QUOTES_KEY));
  }, []);

  const run = useCallback(async (file: File, withQuotes: boolean) => {
    lastFile.current = file;
    setStatus({ kind: "loading", fileName: file.name });
    try {
      const result = await previewPortfolio(file, { quotes: withQuotes });
      setData(result);
      setFileName(file.name);
      setStatus({ kind: "ready", fileName: file.name, data: result });
    } catch (error) {
      const message =
        error instanceof ApiError ? error.message : "Erro inesperado ao ler o arquivo.";
      setStatus({ kind: "error", message });
    }
  }, []);

  const value = useMemo<PortfolioContextValue>(
    () => ({
      status,
      data,
      fileName,
      hidden,
      quotes,
      importFile: (file) => run(file, quotes),
      setQuotes: (enabled) => {
        setQuotesState(enabled);
        writeFlag(QUOTES_KEY, enabled);
        if (lastFile.current) void run(lastFile.current, enabled);
      },
      toggleHidden: () =>
        setHidden((current) => {
          writeFlag(HIDDEN_KEY, !current);
          return !current;
        }),
    }),
    [status, data, fileName, hidden, quotes, run],
  );

  return <PortfolioContext.Provider value={value}>{children}</PortfolioContext.Provider>;
}

export function usePortfolio(): PortfolioContextValue {
  const context = useContext(PortfolioContext);
  if (!context) throw new Error("usePortfolio precisa estar dentro de PortfolioProvider");
  return context;
}

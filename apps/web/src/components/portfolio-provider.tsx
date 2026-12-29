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

import {
  getActivePortfolio,
  loadActivePortfolio,
  PORTFOLIO_RESET_EVENT,
  setActivePortfolio,
} from "@/lib/active-portfolio";
import { hideOnOpen, markIdleSignOut, quotesOn, saveQuotesOn } from "@/lib/privacy-prefs";
import { forgetOpened } from "@/lib/start-screen";
import * as api from "@/lib/api";
import type { Account, ImportResult, ImportSummary, Portfolio } from "@/lib/api";
import { signWithPasskey } from "@/lib/passkeys";

type Session =
  | { kind: "checking" }
  /** Não deu para saber se há sessão: o servidor não respondeu. */
  | { kind: "unavailable" }
  | { kind: "anonymous" }
  /** Entrou com a senha, mas este servidor exige ligar as duas etapas antes dos dados. */
  | { kind: "needs-two-factor"; account: Account }
  | { kind: "signed-in"; account: Account };

type Status =
  { kind: "idle" } | { kind: "loading"; message: string } | { kind: "error"; message: string };

type PortfolioContextValue = {
  session: Session;
  status: Status;
  /** true quando a última chamada não alcançou o servidor; os dados exibidos são os últimos carregados. */
  offline: boolean;
  /** Carteira salva do usuário logado (null até carregar). */
  data: Portfolio | null;
  /** PTAX de venda mais recente, quando a carteira tem dólar; nula sem dólar ou sem cotação. */
  dollar: DollarRate | null;
  imports: ImportSummary[];
  lastImport: ImportResult | null;
  hidden: boolean;
  quotes: boolean;
  /** Carteiras da pessoa (a principal primeiro). */
  portfolios: api.PortfolioInfo[];
  /** A carteira em uso nas telas (a principal até a pessoa trocar). */
  activePortfolio: api.PortfolioInfo | null;
  /** Id escolhido (`null` = a principal); só muda quando a pessoa troca. */
  activePortfolioId: string | null;
  /** Troca a carteira em uso e recarrega tudo. */
  switchPortfolio: (id: string) => Promise<void>;
  /** Relê a lista de carteiras (depois de criar, renomear, apagar ou trocar a principal). */
  refreshPortfolios: () => Promise<void>;
  /** Fixa o id da carteira em uso (antes de trocar a principal, para a aba não pular). */
  pinActivePortfolio: () => void;
  retry: () => Promise<void>;
  /** Relê a carteira (depois de lançar, editar ou classificar algo). */
  refresh: () => Promise<void>;
  /** "two_factor": a senha está certa e falta o código (`confirmTwoFactor`). */
  signIn: (email: string, password: string) => Promise<"signed-in" | "two_factor">;
  confirmTwoFactor: (code: string) => Promise<void>;
  /** Login sem senha: o aparelho escolhe a passkey e confirma a pessoa (biometria ou PIN). */
  signInWithPasskey: () => Promise<void>;
  signUp: (email: string, password: string, invite?: string) => Promise<void>;
  /** `"idle"`: saída por inatividade; a tela de entrada explica uma vez. */
  signOut: (reason?: "idle") => Promise<void>;
  /** Apaga a conta na API e volta ao login sem nada dela na memória. Erros sobem para a tela. */
  deleteAccount: (password: string, confirmation: string, code?: string) => Promise<void>;
  /** "sheet": é a planilha da carteira, que se confere antes de gravar (nada foi importado). */
  importFile: (file: File, restoreExcluded?: boolean, since?: string) => Promise<"sheet" | "done">;
  undoImport: (id: string) => Promise<void>;
  setQuotes: (enabled: boolean) => void;
  toggleHidden: () => void;
};

const PortfolioContext = createContext<PortfolioContextValue | null>(null);

// Só preferências de interface ficam no navegador; os dados vêm da API a cada visita.
const QUOTES_KEY = "carteira:quotes-opt-in";
const HIDDEN_KEY = "carteira:hide-values";
const RECONNECT_EVERY_MS = 10_000;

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

export type DollarRate = { rate: string; date: string | null };

const hasDollars = (portfolio: Portfolio) =>
  [...portfolio.summary, ...portfolio.holdings].some((item) => item.currency === "USD");

const RATE_WAIT_MS = 4000;

/** A cotação do dólar; se falhar ou demorar, a carteira abre sem ela. */
async function dollarRate(): Promise<DollarRate | null> {
  const late = new Promise<null>((resolve) => setTimeout(() => resolve(null), RATE_WAIT_MS));
  const asked = api.getPtax().then(
    ({ rate, date }) => (rate ? { rate, date } : null),
    () => null,
  );
  return Promise.race([asked, late]);
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Erro inesperado.";
}

export function PortfolioProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session>({ kind: "checking" });
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [offline, setOffline] = useState(false);
  const [data, setData] = useState<Portfolio | null>(null);
  const [dollar, setDollar] = useState<DollarRate | null>(null);
  const [imports, setImports] = useState<ImportSummary[]>([]);
  const [lastImport, setLastImport] = useState<ImportResult | null>(null);
  const [hidden, setHidden] = useState(false);
  const [quotes, setQuotesState] = useState(false);
  const quotesRef = useRef(false);
  const [portfolios, setPortfolios] = useState<api.PortfolioInfo[]>([]);
  // null = a principal (padrão da API sem o header).
  const [activeId, setActiveId] = useState<string | null>(null);
  // Cada troca de carteira (ou volta para a principal) muda a geração: respostas de
  // pedidos feitos antes dela são descartadas, nunca aparecem sob o nome da nova.
  const generation = useRef(0);
  // "Abrir sempre com os valores ocultos" vale uma vez por abertura (entrada na conta), não a
  // cada reconexão: quem mostrou os valores depois não os vê escondidos de novo.
  const openPrefsApplied = useRef(false);
  const applyOpenPrefs = useCallback((email: string) => {
    if (openPrefsApplied.current) return;
    openPrefsApplied.current = true;
    if (hideOnOpen(email)) setHidden(true);
    // Sair zera a escolha da aba; a da própria pessoa volta quando ela entra de novo (sem
    // isso, o gráfico de mercado × aplicado passava a mostrar só o custo depois do login).
    if (quotesRef.current) saveQuotesOn(email, true);
    else if (quotesOn(email)) {
      quotesRef.current = true;
      setQuotesState(true);
      writeFlag(QUOTES_KEY, true);
    }
  }, []);

  /** Volta para a tela de login sem deixar nada da conta anterior na memória da página. */
  const signedOut = useCallback(() => {
    // O opt-in de cotações é por pessoa: num navegador da família, quem entrar depois
    // decide de novo antes de qualquer ticker sair para o provedor.
    quotesRef.current = false;
    setQuotesState(false);
    writeFlag(QUOTES_KEY, false);
    // A carteira escolhida também é da pessoa: quem entrar depois começa pela principal.
    setActivePortfolio(null);
    setActiveId(null);
    forgetOpened();
    openPrefsApplied.current = false;
    setPortfolios([]);
    setSession({ kind: "anonymous" });
    setData(null);
    setDollar(null);
    setImports([]);
    setLastImport(null);
    setStatus({ kind: "idle" });
  }, []);

  const handleError = useCallback(
    (error: unknown) => {
      if (error instanceof api.ServiceUnavailableError) {
        // Mantém os dados já carregados na tela; só avisa e tenta de novo depois.
        setOffline(true);
        setStatus({ kind: "idle" });
        return;
      }
      if (error instanceof api.UnauthorizedError) {
        signedOut();
        return;
      }
      if (error instanceof api.ApiError && error.code === api.TWO_FACTOR_SETUP_CODE) {
        // Passou a ser exigida (ou foi desligada) com a tela aberta.
        setData(null);
        setSession((current) =>
          current.kind === "signed-in"
            ? { kind: "needs-two-factor", account: current.account }
            : current,
        );
        setStatus({ kind: "idle" });
        return;
      }
      setStatus({ kind: "error", message: messageOf(error) });
    },
    [signedOut],
  );

  const reload = useCallback(
    async (withQuotes: boolean) => {
      const started = generation.current;
      setStatus({
        kind: "loading",
        message: withQuotes ? "Carregando a carteira e as cotações…" : "Carregando a carteira…",
      });
      try {
        const [portfolio, history, owned] = await Promise.all([
          api.getPortfolio(withQuotes).then(async (loaded) => {
            // Antes de mostrar: sem ela, a tela abriria numa moeda e pularia para "Tudo".
            const rate = hasDollars(loaded) ? await dollarRate() : null;
            if (started === generation.current && rate) setDollar(rate);
            return loaded;
          }),
          api.listImports(),
          api.listPortfolios(),
        ]);
        if (started !== generation.current) return; // a pessoa trocou de carteira no meio
        setData(portfolio);
        setImports(history);
        setPortfolios(owned);
        // A API já cai para a principal se a escolhida sumiu; aqui só acompanha.
        setActiveId(getActivePortfolio());
        setOffline(false);
        setStatus({ kind: "idle" });
      } catch (error) {
        if (started === generation.current) handleError(error);
      }
    },
    [handleError],
  );

  /** Descobre se há sessão e carrega a carteira; usado na abertura e ao reconectar. */
  const connect = useCallback(async () => {
    try {
      const account = await api.me();
      applyOpenPrefs(account.email); // antes da sessão: nenhum valor aparece à mostra
      if (account.two_factor_setup_required) {
        setOffline(false);
        setSession({ kind: "needs-two-factor", account });
        return;
      }
      setSession({ kind: "signed-in", account });
      setOffline(false);
      await reload(quotesRef.current);
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        setOffline(false);
        signedOut();
      } else if (error instanceof api.ServiceUnavailableError) {
        setOffline(true);
        // Logado antes? continua na tela com os últimos dados; senão, tela de indisponível.
        setSession((current) => (current.kind === "signed-in" ? current : { kind: "unavailable" }));
      } else {
        setSession({ kind: "anonymous" });
        setStatus({ kind: "error", message: messageOf(error) });
      }
    }
  }, [reload, signedOut, applyOpenPrefs]);

  useEffect(() => {
    const withQuotes = readFlag(QUOTES_KEY);
    quotesRef.current = withQuotes;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- preferências lidas após montar (evita divergência com o HTML do servidor)
    setHidden(readFlag(HIDDEN_KEY));
    setQuotesState(withQuotes);
    setActiveId(loadActivePortfolio());
    void connect();
  }, [connect]);

  // A carteira ativa foi apagada (por exemplo, noutra aba): a API voltou para a principal.
  useEffect(() => {
    const onReset = () => {
      generation.current += 1;
      setActiveId(null);
      setLastImport(null);
      void reload(quotesRef.current);
    };
    window.addEventListener(PORTFOLIO_RESET_EVENT, onReset);
    return () => window.removeEventListener(PORTFOLIO_RESET_EVENT, onReset);
  }, [reload]);

  const refreshPortfolios = useCallback(async () => {
    try {
      setPortfolios(await api.listPortfolios());
      setActiveId(getActivePortfolio());
    } catch (error) {
      handleError(error);
    }
  }, [handleError]);

  const switchPortfolio = useCallback(
    async (id: string) => {
      // Sempre o id explícito: trocar a principal depois não muda a carteira em uso.
      generation.current += 1;
      setActivePortfolio(id);
      setActiveId(id);
      setLastImport(null);
      await reload(quotesRef.current);
    },
    [reload],
  );

  const pinActivePortfolio = useCallback(() => {
    const main = portfolios.find((item) => item.is_main);
    if (activeId === null && main) {
      setActivePortfolio(main.id);
      setActiveId(main.id);
    }
  }, [portfolios, activeId]);

  const activePortfolio = useMemo(
    () =>
      portfolios.find((item) => item.id === activeId) ??
      portfolios.find((item) => item.is_main) ??
      null,
    [portfolios, activeId],
  );

  const retry = useCallback(async () => {
    if (await api.checkHealth()) await connect();
  }, [connect]);

  // Reconecta sozinho enquanto o servidor estiver fora.
  useEffect(() => {
    if (!offline && session.kind !== "unavailable") return;
    const timer = window.setInterval(() => void retry(), RECONNECT_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [offline, session.kind, retry]);

  const signedIn = useCallback(
    async (entered: api.Account) => {
      applyOpenPrefs(entered.email);
      setStatus({ kind: "idle" });
      // O login não diz se falta ligar as duas etapas; sem resposta, segue e a API decide.
      const account = await api.me().catch(() => entered);
      if (account.two_factor_setup_required) {
        setSession({ kind: "needs-two-factor", account });
        return;
      }
      setSession({ kind: "signed-in", account });
      await reload(quotesRef.current);
    },
    [reload, applyOpenPrefs],
  );

  const value = useMemo<PortfolioContextValue>(
    () => ({
      session,
      status,
      offline,
      data,
      dollar,
      imports,
      lastImport,
      hidden,
      quotes,
      portfolios,
      activePortfolio,
      activePortfolioId: activeId,
      switchPortfolio,
      refreshPortfolios,
      pinActivePortfolio,
      retry,
      refresh: async () => {
        // Depois de lançar, editar, classificar: o imposto pode ter mudado.
        api.ledgerChanged();
        await reload(quotesRef.current);
      },
      signIn: async (email, password) => {
        const result = await api.login(email, password);
        if (result.two_factor_required || result.email === null) return "two_factor";
        await signedIn({ email: result.email });
        return "signed-in";
      },
      confirmTwoFactor: async (code) => signedIn(await api.loginSecondStep(code)),
      signInWithPasskey: async () => {
        const { publicKey } = await api.passkeyLoginOptions();
        await signedIn(await api.loginWithPasskey(await signWithPasskey(publicKey)));
      },
      signUp: async (email, password, invite) =>
        signedIn(await api.register(email, password, invite)),
      signOut: async (reason) => {
        try {
          await api.logout();
        } catch (error) {
          if (error instanceof api.ServiceUnavailableError) {
            // O cookie é HttpOnly: só o servidor encerra a sessão. Fingir que saiu
            // deixaria a sessão válida e a pessoa logada de novo ao recarregar.
            setOffline(true);
            return;
          }
          // 401 = sessão já tinha acabado; qualquer outro erro também cai no login.
        }
        if (reason === "idle") markIdleSignOut();
        signedOut();
      },
      deleteAccount: async (password, confirmation, code) => {
        await api.deleteAccount(password, confirmation, code);
        signedOut();
      },
      importFile: async (file, restoreExcluded = false, since = "") => {
        const started = generation.current;
        setLastImport(null); // se este falhar, o resultado do arquivo anterior não reaparece
        setStatus({ kind: "loading", message: `Importando ${file.name}…` });
        try {
          const result = await api.importFile(file, restoreExcluded, since);
          // Trocou de carteira durante a importação: o resultado não é desta carteira.
          if (started === generation.current) setLastImport(result);
          api.ledgerChanged();
          await reload(quotesRef.current);
        } catch (error) {
          if (error instanceof api.ApiError && error.code === api.PORTFOLIO_SHEET_CODE) {
            setStatus({ kind: "idle" });
            return "sheet";
          }
          handleError(error);
        }
        return "done";
      },
      undoImport: async (id) => {
        setStatus({ kind: "loading", message: "Desfazendo a importação…" });
        try {
          await api.deleteImport(id);
          api.ledgerChanged();
          setLastImport(null);
          await reload(quotesRef.current);
        } catch (error) {
          handleError(error);
        }
      },
      setQuotes: (enabled) => {
        quotesRef.current = enabled;
        setQuotesState(enabled);
        writeFlag(QUOTES_KEY, enabled);
        if (session.kind === "signed-in") saveQuotesOn(session.account.email, enabled);
        void reload(enabled);
      },
      toggleHidden: () =>
        setHidden((current) => {
          writeFlag(HIDDEN_KEY, !current);
          return !current;
        }),
    }),
    [
      session,
      status,
      offline,
      data,
      dollar,
      imports,
      lastImport,
      hidden,
      quotes,
      portfolios,
      activePortfolio,
      activeId,
      switchPortfolio,
      refreshPortfolios,
      pinActivePortfolio,
      retry,
      signedIn,
      reload,
      handleError,
      signedOut,
    ],
  );

  return <PortfolioContext.Provider value={value}>{children}</PortfolioContext.Provider>;
}

export function usePortfolio(): PortfolioContextValue {
  const context = useContext(PortfolioContext);
  if (!context) throw new Error("usePortfolio precisa estar dentro de PortfolioProvider");
  return context;
}

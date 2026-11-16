/**
 * Cliente da API. Tudo passa por `/api/*`, que o Next repassa para a API
 * (`next.config.ts`), então o cookie de sessão é do mesmo site e HttpOnly.
 * Valores monetários chegam como string decimal e só viram número na exibição.
 */
import type { CurrencyCode } from "./format";

export type Position = {
  ticker: string;
  quantity: string;
  average_cost: string;
  total_cost: string;
  currency: CurrencyCode;
  market_price: string | null;
  market_value: string | null;
  unrealized_profit: string | null;
  unrealized_pct: string | null;
  day_change_pct: string | null;
  quote_as_of: string | null;
  /** % do ativo no valor atual estimado da sua moeda. */
  weight_pct: string;
};

export type Sale = {
  trade_date: string;
  ticker: string;
  quantity: string;
  proceeds: string;
  cost_basis: string;
  profit: string;
  currency: CurrencyCode;
};

export type CurrencySummary = {
  currency: CurrencyCode;
  total_cost: string;
  realized_profit: string;
  market_value: string | null;
  unrealized_profit: string | null;
  positions_without_quote: number;
  /** Valor de mercado quando há cotação, senão o custo. */
  current_value: string;
};

export type LineError = { line: number; message: string };

export type Portfolio = {
  source: "ledger" | "template_csv" | "b3_negociacao";
  trades_read: number;
  quotes_requested: boolean;
  errors: LineError[];
  summary: CurrencySummary[];
  positions: Position[];
  realized: Sale[];
};

export type Account = { email: string };

export type ImportResult = {
  import_id: string;
  source: "template_csv" | "b3_negociacao";
  file_name: string;
  trades_read: number;
  inserted: number;
  duplicates: number;
  already_imported: boolean;
  errors: LineError[];
};

export type ImportSummary = {
  id: string;
  source: "template_csv" | "b3_negociacao";
  file_name: string;
  trades_read: number;
  trades_inserted: number;
  created_at: string;
};

export const TEMPLATE_URL = "/api/portfolio/template.csv";

export class ApiError extends Error {}

/** Sessão ausente ou expirada: a interface mostra a tela de login. */
export class UnauthorizedError extends ApiError {}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  // Header próprio: força preflight em chamadas de outros sites (anti-CSRF).
  headers.set("X-Carteira-Client", "web");
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ApiError("Não foi possível falar com a API. Ela está rodando na porta 8000?");
  }
  if (response.status === 401) throw new UnauthorizedError(await errorMessage(response));
  if (!response.ok) throw new ApiError(await errorMessage(response));
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string") return data.detail;
  } catch {
    // resposta sem JSON (ex.: proxy sem a API no ar)
  }
  if (response.status >= 500) {
    return "A API não respondeu. Verifique se ela e o banco estão rodando.";
  }
  return `Não foi possível concluir (erro ${response.status}).`;
}

export const me = () => request<Account>("/auth/me");
export const login = (email: string, password: string) =>
  postJson<Account>("/auth/login", { email, password });
export const register = (email: string, password: string) =>
  postJson<Account>("/auth/register", { email, password });
export const logout = () => request<void>("/auth/logout", { method: "POST" });

export const getPortfolio = (quotes: boolean) =>
  request<Portfolio>(quotes ? "/portfolio?quotes=true" : "/portfolio");

export function importFile(file: File): Promise<ImportResult> {
  const body = new FormData();
  body.append("file", file);
  return request<ImportResult>("/imports", { method: "POST", body });
}

export const listImports = () => request<ImportSummary[]>("/imports");
export const deleteImport = (id: string) =>
  request<void>(`/imports/${encodeURIComponent(id)}`, { method: "DELETE" });

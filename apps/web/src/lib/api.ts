/**
 * Cliente da API para a prévia da carteira. Valores monetários chegam como string
 * decimal e só são convertidos na exibição (lib/format.ts).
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

export type PortfolioPreview = {
  source: "template_csv" | "b3_negociacao";
  trades_read: number;
  quotes_requested: boolean;
  errors: { line: number; message: string }[];
  summary: CurrencySummary[];
  positions: Position[];
  realized: Sale[];
};

export const TEMPLATE_URL = "/api/portfolio/template.csv";

export class ApiError extends Error {}

export async function previewPortfolio(
  file: File,
  options: { quotes: boolean } = { quotes: false },
): Promise<PortfolioPreview> {
  const body = new FormData();
  body.append("file", file);
  let response: Response;
  try {
    const query = options.quotes ? "?quotes=true" : "";
    // Header customizado: força preflight em requisições de outros sites (anti-CSRF).
    response = await fetch(`/api/portfolio/preview${query}`, {
      method: "POST",
      body,
      headers: { "X-Carteira-Client": "web" },
    });
  } catch {
    throw new ApiError("Não foi possível falar com a API. Ela está rodando na porta 8000?");
  }
  if (!response.ok) {
    throw new ApiError(await errorMessage(response));
  }
  return (await response.json()) as PortfolioPreview;
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string") return data.detail;
  } catch {
    // resposta sem JSON (ex.: proxy sem a API no ar)
  }
  if (response.status >= 500) {
    return "A API não respondeu. Verifique se ela está rodando na porta 8000.";
  }
  return `Não foi possível processar o arquivo (erro ${response.status}).`;
}

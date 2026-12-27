/**
 * Cliente da API. Tudo passa por `/api/*`, que o Next repassa para a API
 * (`next.config.ts`), então o cookie de sessão é do mesmo site e HttpOnly.
 * Valores monetários chegam como string decimal e só viram número na exibição.
 */
import type { AssetGroup, CodePart } from "./income-groups";
export type { AssetGroup, CodePart } from "./income-groups";
import {
  getActivePortfolio,
  PORTFOLIO_HEADER,
  PORTFOLIO_NOT_FOUND_CODE,
  resetActivePortfolio,
} from "./active-portfolio";
import type { HoldingIndexer, HoldingTreasury, TaxRegime } from "./fixed-income";
import type { CompareInput } from "./fixed-income-compare";
import type { CurrencyCode } from "./format";

export type Position = {
  ticker: string;
  /** Nome público ("Itaúsa"), que vem com a cotação; sem cotação, nulo. */
  name?: string | null;
  quantity: string;
  average_cost: string;
  total_cost: string;
  currency: CurrencyCode;
  market_price: string | null;
  market_value: string | null;
  unrealized_profit: string | null;
  unrealized_pct: string | null;
  day_change_pct: string | null;
  /** (cotação − preço médio) ÷ preço médio × 100: negativo = abaixo do PM. */
  price_vs_average_pct: string | null;
  quote_as_of: string | null;
  /** % do ativo na carteira inteira da moeda (bolsa, renda fixa e outros, sem a reserva). */
  weight_pct: string;
  /** Classe escolhida pela pessoa ou sugerida pelo código. */
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  /** Corretoras em que o ativo está, pelas negociações que a informam. */
  brokers?: string[];
  /** Quanto do ativo está em cada corretora, em % (`broker` nulo = não informada). */
  broker_split?: { broker: string | null; pct: string }[];
  /** Bonificação ou subscrição sem custo informado: o preço médio está incompleto. */
  cost_pending: boolean;
  /** Proventos recebidos do ativo (todo o histórico). */
  income_received: string;
  /** Valor de mercado − valor aplicado + proventos (só com cotação). */
  total_return: string | null;
  total_return_pct: string | null;
  /** Quanto o valor da posição mudou desde o fechamento anterior. */
  day_change: string | null;
  ceiling_price: string | null;
  /** (teto − cotação) ÷ teto × 100: positivo = abaixo do teto. */
  ceiling_gap_pct: string | null;
  /** Sugestão pelo método Bazin (proventos por ação de 12 meses ÷ 6%). */
  bazin_ceiling: string | null;
  /** Proventos recorrentes por cota em 12 meses: a base da sugestão, para refazer com outra taxa. */
  recurring_per_share: string | null;
  /** Meses seguidos com o ativo, até 12. */
  months_held: number | null;
  /** % do ativo no valor das posições da classe. */
  class_weight_pct: string;
  /** Meta do ativo dentro da classe. */
  target_pct: string | null;
  /** Quanto falta (+) ou sobra (−) para a meta do ativo. */
  target_gap: string | null;
};

export type Sale = {
  trade_date: string;
  ticker: string;
  quantity: string;
  proceeds: string;
  cost_basis: string;
  profit: string;
  currency: CurrencyCode;
  /** O custo baixado inclui ações de bonificação ou subscrição com custo a informar. */
  cost_pending: boolean;
  /** Parte casada com compra do mesmo dia (day trade): fora do preço médio. */
  day_trade?: boolean;
};

/** O custo de uma posição em dólar nas duas moedas (cada compra pela PTAX do dia). */
export type DollarCost = {
  ticker: string;
  cost_usd: string;
  cost_brl: string;
  /** Falta o custo de um evento: os números estão incompletos. */
  cost_pending: boolean;
};
export const getDollarCosts = () =>
  request<{ items: DollarCost[]; unavailable: string | null }>("/portfolio/dollar-cost");

/** Uma venda contra ter ficado com as ações (`/portfolio/unsold`). */
export type UnsoldSale = {
  trade_date: string;
  ticker: string;
  currency: CurrencyCode;
  quantity: string;
  proceeds: string;
  /** Com os desdobramentos depois da venda. */
  quantity_now: string;
  value_now: string;
  /** Proventos com data-ex depois da venda, brutos. */
  income: string;
  /** Positivo: ter ficado renderia mais. */
  difference: string;
};
export type UnsoldReport = { items: UnsoldSale[]; missing: string[]; left_out: number };

/** Envia só os códigos ao provedor de cotações; chamar só pelo clique. */
export const getUnsold = () => request<UnsoldReport>("/portfolio/unsold");

export type CurrencySummary = {
  currency: CurrencyCode;
  total_cost: string;
  realized_profit: string;
  market_value: string | null;
  unrealized_profit: string | null;
  positions_without_quote: number;
  /** Valor de mercado quando há cotação, senão o custo. */
  current_value: string;
  /** Renda fixa e outros fora da reserva de emergência. */
  holdings_value: string;
  /** Patrimônio: posições + renda fixa e outros (sem a reserva). */
  net_worth: string;
  /** Proventos recebidos na moeda (todo o histórico). */
  income_received: string;
  /** Resultado das posições com cotação somando os proventos de cada ativo. */
  total_return: string | null;
  total_return_pct: string | null;
};

export type LineError = { line: number; message: string };

export type AssetClass =
  | "acoes"
  | "fiis"
  | "etfs"
  | "bdrs"
  | "stocks"
  | "etfs_exterior"
  | "reits"
  | "renda_fixa"
  | "tesouro"
  | "fundos"
  | "cripto"
  | "caixa"
  | "outros";

export type CustomClassRef = { id: string; name: string };
/** Classe criada pela pessoa (ADR 0035): `base_class` manda no imposto. */
export type CustomClass = CustomClassRef & { currency: CurrencyCode; base_class: AssetClass };

/** Total de uma classe dentro do patrimônio de uma moeda, com a meta (se houver). */
export type ClassSlice = {
  currency: CurrencyCode;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  current_value: string;
  total_cost: string;
  weight_pct: string;
  target_pct: string | null;
  positions: number;
  /** Quanto falta (+) ou sobra (−) para a meta da classe, no valor de hoje. */
  target_gap: string | null;
};

/** Meta de um ativo dentro da sua classe (as de uma classe somam 100%). */
export type TickerTarget = {
  currency: CurrencyCode;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  ticker: string;
  target_pct: string;
};

export type Portfolio = {
  source: "ledger" | "template_csv" | "b3_negociacao";
  trades_read: number;
  quotes_requested: boolean;
  errors: LineError[];
  summary: CurrencySummary[];
  positions: Position[];
  realized: Sale[];
  classes: ClassSlice[];
  /** Investimentos acompanhados pelo valor (inclusive os da reserva). */
  holdings: Holding[];
  ticker_targets: TickerTarget[];
  /** Todas as classes criadas pela pessoa, mesmo sem ativo. */
  custom_classes?: CustomClass[];
  /** Custos lançados de compras e vendas, por ano (o mais recente primeiro). */
  trading_costs: YearCosts[];
};

export type YearCosts = { year: number; currency: CurrencyCode; amount: string };

/**
 * `two_factor` e `two_factor_setup_required` só vêm de `/auth/me`. O segundo diz que este
 * servidor só abre os dados com a verificação em duas etapas, e a pessoa ainda não a ligou.
 */
export type Account = {
  email: string;
  two_factor?: boolean;
  two_factor_setup_required?: boolean;
  /** Abre a tela Administração (ADR 0033); a API confere de novo em todo pedido. */
  admin?: boolean;
};

/** `code` do 403 de quem ainda não ligou a verificação em duas etapas obrigatória. */
export const TWO_FACTOR_SETUP_CODE = "two_factor_setup_required";

export type ImportSource = "template_csv" | "b3_negociacao" | "b3_movimentacao";

export type ImportCountKind = "trades" | "events" | "income" | "fixed_income" | "rights";

export type ImportResult = {
  import_id: string;
  source: ImportSource;
  /** "statement" = extrato de Movimentação inteiro; "trades" = negociações. */
  kind: "trades" | "statement";
  file_name: string;
  trades_read: number;
  inserted: number;
  duplicates: number;
  already_imported: boolean;
  /** Linhas com problema no arquivo. */
  errors: LineError[];
  /** Lançamentos do extrato que não fecharam com a carteira salva (linha e motivo). */
  rejected: LineError[];
  breakdown: { kind: ImportCountKind; read: number; inserted: number }[];
  /** Linhas ignoradas de propósito, por tipo de movimentação. */
  skipped: { label: string; count: number }[];
  notes: string[];
  /** Linhas deste arquivo que a pessoa excluiu antes e seguem de fora. */
  excluded: number;
  /** Importou só a partir desta data; `older` linhas são de antes e ficaram de fora. */
  since: string | null;
  older: number;
};

export type ImportSummary = {
  id: string;
  source: ImportSource;
  file_name: string;
  trades_read: number;
  trades_inserted: number;
  created_at: string;
};

export const TEMPLATE_URL = "/api/portfolio/template.csv";

/** Erro da API; `code` é um identificador estável quando a tela precisa reagir (ex.: `challenge_expired`). */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string | null = null,
    readonly status: number | null = null,
  ) {
    super(message);
  }
}

/** Sessão ausente ou expirada: a interface mostra a tela de login. */
export class UnauthorizedError extends ApiError {}

/** API fora do ar ou inalcançável: a interface avisa e tenta de novo, sem apagar dados. */
export class ServiceUnavailableError extends ApiError {
  constructor() {
    super("Servidor indisponível no momento. Seus dados continuam salvos.");
  }
}

const GATEWAY_STATUSES = new Set([500, 502, 503, 504]);

const PORTFOLIO_GONE =
  "A carteira escolhida não existe mais. Voltamos para a carteira principal: confira e tente de novo.";

/**
 * Chama a API e traduz os erros; devolve a resposta bruta (JSON ou arquivo).
 *
 * Manda a carteira ativa no header (ADR 0009). Se ela sumiu (apagada noutra aba), volta
 * para a principal e avisa o app; uma leitura é repetida uma vez, uma gravação não (ela
 * iria para a principal sem a pessoa querer).
 */
async function send(path: string, init: RequestInit = {}, retried = false): Promise<Response> {
  const headers = new Headers(init.headers);
  // Header próprio: força preflight em chamadas de outros sites (anti-CSRF).
  headers.set("X-Carteira-Client", "web");
  const portfolio = getActivePortfolio();
  if (portfolio !== null) headers.set(PORTFOLIO_HEADER, portfolio);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ServiceUnavailableError();
  }
  if (!response.ok) {
    const { detail, code } = await apiDetail(response);
    if (response.status === 404 && code === PORTFOLIO_NOT_FOUND_CODE && portfolio !== null) {
      resetActivePortfolio();
      const reading = (init.method ?? "GET").toUpperCase() === "GET";
      if (reading && !retried) return send(path, init, true);
      throw new ApiError(PORTFOLIO_GONE, "portfolio_gone");
    }
    const message = detail ?? `Não foi possível concluir (erro ${response.status}).`;
    if (response.status === 401) throw new UnauthorizedError(message, code);
    // 5xx sem corpo da API = o proxy não alcançou o servidor (fora do ar).
    if (detail === null && GATEWAY_STATUSES.has(response.status)) {
      throw new ServiceUnavailableError();
    }
    throw new ApiError(message, code, response.status);
  }
  return response;
}

/** Leituras iguais ainda em andamento: duas partes da tela dividem a mesma resposta. */
const reading = new Map<string, Promise<unknown>>();

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // Só a leitura simples (sem corpo, sinal ou header próprio) pode ser dividida.
  if (init !== undefined) {
    if ((init.method ?? "GET").toUpperCase() === "GET") return read<T>(path, init);
    // Depois de uma gravação ninguém pega carona numa leitura de antes dela.
    reading.clear();
    try {
      return await read<T>(path, init);
    } finally {
      reading.clear();
    }
  }
  const key = `${getActivePortfolio() ?? ""} ${path}`;
  const running = reading.get(key);
  if (running) return running as Promise<T>;
  const started = read<T>(path).finally(() => {
    if (reading.get(key) === started) reading.delete(key);
  });
  reading.set(key, started);
  return started;
}

async function read<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init);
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

type ApiDetail = { detail: string | null; code: string | null };

async function apiDetail(response: Response): Promise<ApiDetail> {
  try {
    const data = (await response.json()) as { detail?: unknown; code?: unknown };
    const code = typeof data.code === "string" ? data.code : null;
    if (typeof data.detail === "string") return { detail: data.detail, code };
    // Validação do formato (lista do FastAPI, em inglês): mensagem única em português.
    if (Array.isArray(data.detail))
      return {
        detail: "Algum campo veio fora do formato aceito. Confira e tente de novo.",
        code,
      };
    return { detail: null, code };
  } catch {
    return { detail: null, code: null }; // resposta sem JSON (ex.: proxy sem a API no ar)
  }
}

/** true se a API respondeu ao /health (usado para reconectar sozinho). */
export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    return response.ok;
  } catch {
    return false;
  }
}

export const me = () => request<Account>("/auth/me");
/** Com a verificação em duas etapas ligada, a senha certa pede o código (`two_factor_required`). */
export type LoginResult = { email: string | null; two_factor_required: boolean };

export const login = (email: string, password: string) =>
  postJson<LoginResult>("/auth/login", { email, password });
/** Segunda etapa: código do aplicativo autenticador ou um código de recuperação. */
export const loginSecondStep = (code: string) => postJson<Account>("/auth/login/2fa", { code });
export const register = (email: string, password: string, invite?: string) =>
  postJson<Account>("/auth/register", invite ? { email, password, invite } : { email, password });
export const logout = () => request<void>("/auth/logout", { method: "POST" });

export const getPortfolio = (quotes: boolean) =>
  request<Portfolio>(quotes ? "/portfolio?quotes=true" : "/portfolio");

/** `restoreExcluded` traz de volta as linhas deste arquivo que a pessoa tinha excluído;
 * com `since` (AAAA-MM-DD), só entra o que o arquivo traz a partir dessa data. */
export function importFile(file: File, restoreExcluded = false, since = ""): Promise<ImportResult> {
  const body = new FormData();
  body.append("file", file);
  if (restoreExcluded) body.append("restore_excluded", "true");
  if (since) body.append("since", since);
  return request<ImportResult>("/imports", { method: "POST", body });
}

export type NoteLine = {
  side: "buy" | "sell";
  ticker: string | null;
  title: string;
  quantity: string;
  price: string;
  value: string;
  fee: string;
  status: "matched" | "ambiguous" | "missing";
  /** Só quando falta: nada nos dias, outro ativo, quantidade ou preço diferente, já usado. */
  reason: "no_trades" | "no_asset" | "different" | "taken" | "rights" | null;
  trade_ids: string[];
  previous_trade_id: string | null;
  /** O lançamento casado (ou oferecido) é de até 5 dias fora das datas da nota. */
  near: boolean;
  /** Código provável para lançar pela nota: o da nota, o lembrado ou o do Cadastro. */
  suggested_ticker: string | null;
};
export type NotePreview = {
  key: string;
  /** Posição do arquivo, no envio, de onde a nota veio. */
  file: number;
  number: string;
  trade_date: string;
  settlement_date: string;
  costs: string;
  withheld: string;
  /** O IRRF impresso saiu do líquido da nota: vale na apuração do imposto. */
  withheld_retained: boolean;
  applied: boolean;
  lines: NoteLine[];
};
export type NoteTradeOption = {
  id: string;
  trade_date: string;
  is_settlement_date: boolean;
  ticker: string;
  side: "buy" | "sell";
  quantity: string;
  price: string;
  fees: string;
};
/** Um arquivo do envio: quantas notas deu, ou por que não deu. */
export type NoteFileResult = { notes: number; error: string | null; code: string | null };
export type NotesPreview = {
  files: NoteFileResult[];
  notes: NotePreview[];
  trades: NoteTradeOption[];
  errors: (LineError & { file: number })[];
};
/** As taxas da linha vão para `trade_id`, ou a linha vira um lançamento novo de `ticker`. */
/** `adjust`: o lançamento ligado à mão passa a ter a quantidade e o preço da nota. */
export type NoteAssignment =
  | { note: string; line: number; trade_id: string; adjust?: true }
  | { note: string; line: number; ticker: string };
export type NotesApplied = {
  notes: number;
  trades: number;
  redated: number;
  dates_kept: boolean;
  /** Lançamentos criados pela nota. */
  created: number;
  /** Lançamentos corrigidos com a quantidade e o preço da nota. */
  adjusted: number;
};
export type NoteUndone = {
  restored: number;
  kept: number;
  dates_kept: boolean;
  /** Lançamentos que a nota tinha criado e saíram com ela. */
  removed: number;
};
export type SavedNote = {
  id: string;
  number: string;
  trade_date: string;
  costs: string;
  withheld: string;
  file_name: string;
  trades: number;
  created_at: string;
  /** Linhas que ficaram sem aplicar (a nota está pendente) e, delas, os direitos. */
  left_out: number;
  rights_left_out: number;
};

/** O PDF e a senha vão a cada pedido: o servidor não guarda nenhum dos dois. */
function noteForm(files: File[], password: string): FormData {
  const body = new FormData();
  for (const file of files) body.append("file", file);
  body.append("password", password);
  return body;
}

export const previewNotes = (files: File[], password: string) =>
  request<NotesPreview>("/imports/brokerage-notes/preview", {
    method: "POST",
    body: noteForm(files, password),
  });

export function applyNotes(files: File[], password: string, chosen: NoteAssignment[]) {
  const body = noteForm(files, password);
  body.append("assignments", JSON.stringify(chosen));
  return request<NotesApplied>("/imports/brokerage-notes", { method: "POST", body });
}

export const listNotes = () => request<SavedNote[]>("/imports/brokerage-notes");
export const undoNote = (id: string) =>
  request<NoteUndone>(`/imports/brokerage-notes/${encodeURIComponent(id)}`, { method: "DELETE" });

export type LendingSettlement = {
  id: string;
  note_number: string;
  lender: boolean;
  ticker: string;
  opened_on: string;
  due_on: string;
  settled_on: string;
  rate: string;
  quantity_original: number;
  quantity_settled: number;
  quantity_open: number;
  contract_value: string;
  gross: string;
  /** Com o sinal impresso na nota. */
  withheld: string;
  net: string;
};
export type LendingYear = {
  year: number;
  count: number;
  gross: string;
  withheld: string;
  net: string;
};
export type Lending = {
  open: LendingSettlement[];
  years: LendingYear[];
  settlements: LendingSettlement[];
};
export type LendingSheet = { file: number; line: number; message: string };
export type LendingSaved = {
  saved: number;
  repeated: number;
  files: { contracts: number; error: string | null; code: string | null }[];
  errors: LendingSheet[];
  warnings: LendingSheet[];
};
export const getLending = () => request<Lending>("/imports/lending-notes");
export const uploadLendingNotes = (files: File[], password: string) =>
  request<LendingSaved>("/imports/lending-notes", {
    method: "POST",
    body: noteForm(files, password),
  });
export const deleteLendingNote = (number: string) =>
  request<void>(`/imports/lending-notes/by-note/${encodeURIComponent(number)}`, {
    method: "DELETE",
  });
export const deleteLendingSettlement = (id: string) =>
  request<void>(`/imports/lending-notes/${encodeURIComponent(id)}`, { method: "DELETE" });

export const listImports = () => request<ImportSummary[]>("/imports");
export const deleteImport = (id: string) =>
  request<void>(`/imports/${encodeURIComponent(id)}`, { method: "DELETE" });

export type ExportedFile = { blob: Blob; fileName: string };

export type SheetFormat = "xlsx" | "csv";
/** `code` da API quando o arquivo enviado em "Importar" é a planilha da carteira. */
export const PORTFOLIO_SHEET_CODE = "portfolio_sheet";

export type SheetTrade = Pick<
  TradeItem,
  "trade_date" | "ticker" | "side" | "quantity" | "unit_price" | "fees" | "currency"
>;
export type SheetIncome = Pick<
  IncomeEventItem,
  "pay_date" | "ex_date" | "ticker" | "kind" | "per_share" | "quantity" | "currency"
> & {
  /** `null` em quem é por cota: o total sai da posição, ao gravar. */
  amount: string | null;
};
export type SheetChange<T> = {
  key: string;
  line: number | null;
  before: T | null;
  after: T | null;
};
/** `items` traz no máximo 500; `total` conta todos. */
export type SheetGroup<T> = { total: number; items: SheetChange<T>[] };
/** Uma aba da planilha comparada com a carteira. */
export type SheetTab<T> = {
  updates: SheetGroup<T>;
  creates: SheetGroup<T>;
  /** Estão na carteira e não na planilha. */
  missing: SheetGroup<T>;
  unchanged: number;
  unknown_ids: number;
  can_delete_missing: boolean;
  /** As primeiras; `error_total` conta todas. */
  errors: LineError[];
  error_total: number;
};
export type SheetPreview = SheetTab<SheetTrade> & {
  fingerprint: string;
  /** `null` quando o arquivo não tem a aba de proventos. `derived_ignored`: por cota com
   * quantidade ou total mudados, que não são usados. */
  income: (SheetTab<SheetIncome> & { derived_ignored: number }) | null;
};
export type SheetApplied = {
  updated: number;
  created: number;
  deleted: number;
  income_updated: number;
  income_created: number;
  income_deleted: number;
};

/** A carteira em uso, para editar e enviar de volta: o Excel leva também os proventos. */
export async function downloadTradeSheet(format: SheetFormat): Promise<ExportedFile> {
  const response = await send(`/trades/sheet?file_format=${format}`, { cache: "no-store" });
  return { blob: await response.blob(), fileName: attachmentName(response) };
}

/** Antes e depois da planilha editada; não grava nada. */
export function previewTradeSheet(file: File): Promise<SheetPreview> {
  const body = new FormData();
  body.append("file", file);
  return request<SheetPreview>("/trades/sheet/preview", { method: "POST", body });
}

/** Grava o que foi conferido; 409 se a carteira mudou desde então. */
export function applyTradeSheet(
  file: File,
  choices: {
    fingerprint: string;
    skipped: string[];
    deleteMissing: boolean;
    deleteMissingIncome: boolean;
  },
): Promise<SheetApplied> {
  const body = new FormData();
  body.append("file", file);
  body.append("fingerprint", choices.fingerprint);
  body.append("skipped", choices.skipped.join(","));
  body.append("delete_missing", String(choices.deleteMissing));
  body.append("delete_missing_income", String(choices.deleteMissingIncome));
  return request<SheetApplied>("/trades/sheet", { method: "POST", body });
}

const FALLBACK_EXPORT_NAME = "carteira-export.json";

/** Nome sugerido pelo `Content-Disposition`, aceitando só caracteres seguros. */
function attachmentName(response: Response): string {
  const header = response.headers.get("content-disposition") ?? "";
  const match = /filename="([\w.-]+)"/.exec(header);
  return match?.[1] ?? FALLBACK_EXPORT_NAME;
}

/**
 * LGPD: todos os dados da conta em JSON, como arquivo para baixar. Pede a senha (e o código,
 * com o 2FA ligado): o cookie sozinho, se roubado, não leva os dados.
 */
export async function exportData(password: string, code?: string): Promise<ExportedFile> {
  const response = await send("/account/export", {
    method: "POST",
    body: JSON.stringify({ password, code: code || undefined }),
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
  });
  return { blob: await response.blob(), fileName: attachmentName(response) };
}

/**
 * Encerra as sessões dos outros aparelhos (pede a senha e, com o 2FA ligado, um código);
 * devolve quantas caíram.
 */
export async function revokeOtherSessions(password: string, code?: string): Promise<number> {
  const result = await postJson<{ revoked: number }>("/account/sessions/revoke-others", {
    password,
    code: code || undefined,
  });
  return result.revoked;
}

/**
 * Troca a senha (pede a atual e, com o 2FA ligado, um código). Os outros aparelhos saem;
 * este recebe um cookie de sessão novo.
 */
export const changePassword = (currentPassword: string, newPassword: string, code?: string) =>
  postJson<void>("/account/password", {
    current_password: currentPassword,
    new_password: newPassword,
    code: code || undefined,
  });

/** Senha nova com o link de uso único gerado por quem administra o app (sem login). */
export const resetPassword = (token: string, newPassword: string) =>
  postJson<void>("/auth/password/reset", { token, new_password: newPassword });

/** Apaga a conta: senha, a palavra de confirmação e, com o 2FA ligado, um código. */
export const deleteAccount = (password: string, confirmation: string, code?: string) =>
  postJson<void>("/account/delete", { password, confirmation, code: code || undefined });

// --- Lançamentos -----------------------------------------------------------------

export type TradeSide = "buy" | "sell";

export type TradeItem = {
  id: string;
  trade_date: string;
  ticker: string;
  side: TradeSide;
  quantity: string;
  unit_price: string;
  fees: string;
  /** Compra: o que saiu (com custos). Venda: o que entrou (líquido). */
  total: string;
  currency: CurrencyCode;
  source: "manual" | "import";
  import_id: string | null;
  import_file_name: string | null;
  created_at: string;
  /** Linha do arquivo corrigida pela pessoa (continua do arquivo; reimportar não desfaz). */
  edited_at: string | null;
  /** Data da liquidação (extrato de Movimentação), não do pregão: estimativa no imposto. */
  is_settlement_date: boolean;
  /** Corretora ou banco (só para a pessoa se achar); `null` = não informada. */
  institution: string | null;
  /** Venda lançada mesmo maior que a posição, para corrigir depois. */
  accepts_shortfall: boolean;
};

export type TradeInput = {
  trade_date: string;
  ticker: string;
  side: TradeSide;
  quantity: string;
  unit_price: string;
  fees: string;
  currency: CurrencyCode;
  /** Na edição, campo ausente mantém a corretora salva. */
  institution?: string | null;
  /** Grava mesmo com venda maior que a posição (a central cobra o que falta). */
  accept_shortfall?: boolean;
};

export const listTrades = () => request<TradeItem[]>("/trades");

// Central de inconsistências (Posições): o que deixa o preço médio ou o resultado errado.
export type PortfolioIssueKind =
  | "cost_pending"
  | "zero_cost"
  | "ticker_change"
  | "sale_shortfall"
  | "price_outlier"
  | "value_outlier"
  | "income_without_position"
  | "income_quantity_mismatch";
export type PortfolioIssue = {
  kind: PortfolioIssueKind;
  ticker: string;
  /** Troca de código: o código antigo, com a mesma quantidade. */
  other: string | null;
  /** Preço fora da curva: a negociação, o preço lançado, o fechamento do dia e a diferença em %.
   * Valor fora do padrão: o total (`price`), o valor do meio das outras (`close`) e a `quantity`. */
  trade_id: string | null;
  trade_date: string | null;
  price: string | null;
  currency: CurrencyCode | null;
  close: string | null;
  deviation: string | null;
  /** Avisos de provento (ADR 0023): o provento, as datas, a quantidade gravada e a da carteira.
   * Venda maior que a posição: `quantity` é a vendida e `held`, a que havia para vender. */
  income_id: string | null;
  pay_date: string | null;
  ex_date: string | null;
  quantity: string | null;
  held: string | null;
  /** Aviso que se pode confirmar ("está certo"): vai de volta em `confirmIssue`. */
  fingerprint?: string | null;
};
export type PortfolioIssues = {
  items: PortfolioIssue[];
  prices_checked: boolean;
  /** Avisos confirmados pela pessoa e escondidos até o lançamento mudar. */
  confirmed?: number;
};
/** Com `quotes`, compara os preços com os fechamentos (só os códigos saem). */
/** Direitos e recibos de subscrição (ADR 0030): fora da carteira, só a posição. */
export type RightsMoveKind =
  "received" | "bought" | "sold" | "exercised" | "lapsed" | "receipt" | "converted";
export type RightsMove = {
  day: string;
  kind: RightsMoveKind;
  quantity: string;
  unit_price: string | null;
};
export type RightsPosition = {
  ticker: string;
  kind: "right" | "receipt";
  main_ticker: string | null;
  quantity: string;
  received: string;
  exercised: string;
  lapsed: string;
  converted: string;
  converted_on: string | null;
  /** Pago em compras de direitos (BRL). */
  bought: string | null;
  /** Recebido nas vendas com preço (BRL). */
  sold: string | null;
  sold_without_price: boolean;
  moves: RightsMove[];
};
export const listRights = () => request<RightsPosition[]>("/portfolio/rights");
export const getPortfolioIssues = (quotes: boolean) =>
  request<PortfolioIssues>(`/portfolio/issues${quotes ? "?quotes=true" : ""}`);
/** "Está certo assim": o aviso some até a negociação ou o provento mudar. */
export const confirmIssue = (issue: PortfolioIssue) =>
  postJson<void>("/portfolio/issues/confirm", {
    kind: issue.kind,
    ref_id: issue.income_id ?? issue.trade_id,
    fingerprint: issue.fingerprint,
  });
/** Desfaz as confirmações da carteira em uso: os avisos voltam. */
export const clearIssueConfirmations = () =>
  request<void>("/portfolio/issues/confirmations", { method: "DELETE" });
/** Histórico do ativo: o que a carteira considera, em ordem, com a posição depois de cada passo. */
export type AssetHistoryKind =
  "buy" | "sell" | "split" | "reverse_split" | "bonus" | "subscription" | "amortization" | "income";
export type AssetHistoryRow = {
  id: string;
  day: string;
  kind: AssetHistoryKind;
  source: "import" | "manual" | "note" | "auto";
  /** No provento, a quantidade gravada (null quando o provento não tem). */
  quantity: string | null;
  /** Posição depois; no provento, a da carteira na data comparada (`held_on`). */
  held: string;
  currency: CurrencyCode;
  unit_price: string | null;
  amount: string | null;
  fees: string | null;
  average: string | null;
  result: string | null;
  cost_pending: boolean;
  income_kind: string | null;
  held_on: string | null;
  /** Provento de um recibo ou direito ligado (HGLG13 no histórico do HGLG11). */
  code?: string | null;
  /** Negócio de nota de corretagem: os custos da nota são rateados pelo valor de cada operação. */
  note: AssetHistoryNote | null;
  /** A corretora da compra ou venda. */
  institution?: string | null;
};
export type AssetHistoryNote = {
  number: string;
  trade_date: string;
  /** Custos totais da nota (corretagem, emolumentos, taxas). */
  costs: string;
  /** Operações da nota que dividiram esses custos. */
  operations: number;
};
export const getAssetHistory = (ticker: string) =>
  request<AssetHistoryRow[]>(`/portfolio/assets/${encodeURIComponent(ticker)}/history`);
export const createTrade = (input: TradeInput) => postJson<{ id: string }>("/trades", input);
/** Lançamentos por pedido em "definir a corretora em lote" (o limite da API). */
const BROKER_BATCH = 5000;
/** A mesma corretora em vários lançamentos; devolve quantos mudaram. */
export async function setTradesBroker(ids: string[], institution: string): Promise<number> {
  let updated = 0;
  for (let start = 0; start < ids.length; start += BROKER_BATCH) {
    const part = await request<{ updated: number }>("/trades/institution", {
      method: "PUT",
      body: JSON.stringify({ trade_ids: ids.slice(start, start + BROKER_BATCH), institution }),
      headers: { "Content-Type": "application/json" },
    });
    updated += part.updated;
  }
  return updated;
}
export const updateTrade = (id: string, input: TradeInput) =>
  request<{ id: string }>(`/trades/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const deleteTrade = (id: string) =>
  request<void>(`/trades/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Evolução --------------------------------------------------------------------

export type MonthFlow = {
  /** AAAA-MM */
  month: string;
  currency: CurrencyCode;
  bought: string;
  sold: string;
  invested: string;
};

/** `of`: só os ativos de uma classe. */
export const getHistory = (
  of: { asset_class: AssetClass; custom_class?: { id: string } | null } | null = null,
) => {
  const params = new URLSearchParams();
  if (of) params.set("asset_class", of.asset_class);
  if (of?.custom_class) params.set("custom_class", of.custom_class.id);
  return request<MonthFlow[]>(`/portfolio/history${of ? `?${params.toString()}` : ""}`);
};

// --- Proventos -------------------------------------------------------------------

export type IncomeKind = "dividendo" | "jcp" | "rendimento" | "outro";

export type IncomeSummary = {
  currency: CurrencyCode;
  total: string;
  last_12_months: string;
  monthly_average: string;
  /** Quantos meses fechados entram na média: desde o primeiro provento, de 0 a 12. */
  average_months: number;
  this_month: string;
  previous_month: string;
  /** Pagamento depois de hoje: anunciado ou estimado, ainda não recebido. */
  upcoming: string;
  /** Quanto do recebido é estimativa do anúncio: a data passou e nenhum extrato confirmou. */
  estimated_total: string;
  estimated_12_months: string;
  estimated_this_month: string;
};

/** Um dos próximos 12 meses: real lançado, estimado pela data com, anunciado com a data
 * com por vir (quantidade de hoje) e a referência pelo mesmo mês do último ano. */
export type IncomeOutlookMonth = {
  month: string;
  currency: CurrencyCode;
  recorded: string;
  estimated: string;
  announced: string;
  expected: string;
};

/** Metas salvas da pessoa, em reais: patrimônio líquido ou renda passiva por mês. */
export type GoalKind = "net_worth" | "passive_income";
export type Goal = { kind: GoalKind; target: string; target_month: string | null };

/** Objetivo com nome e prazo, em reais. */
/** As premissas de um cenário guardado do simulador (números em texto exato, com ponto). */
export type ScenarioInputs = {
  goal: "amount" | "income";
  start: string;
  monthly: string;
  target: string;
  years: number;
  rate_kind: "yearly" | "cdi" | "ipca";
  low: string;
  base: string;
  high: string;
  inflation: string;
  raise_pct: string;
  fee: string;
  tax: "none" | "letters" | "regressive" | "shares";
  withdraw: string;
  withdraw_year: number | null;
  keep_investing: boolean;
  volatility: string;
  one_offs: { kind: "in" | "out"; year: number; amount: string }[];
};
export type SavedScenario = { id: string; name: string; inputs: ScenarioInputs };

export const listScenarios = () => request<SavedScenario[]>("/simulator-scenarios");
export const createScenario = (name: string, inputs: ScenarioInputs) =>
  postJson<{ id: string }>("/simulator-scenarios", { name, inputs });
export const updateScenario = (id: string, name: string, inputs: ScenarioInputs) =>
  request<void>(`/simulator-scenarios/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify({ name, inputs }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteScenario = (id: string) =>
  request<void>(`/simulator-scenarios/${encodeURIComponent(id)}`, { method: "DELETE" });

export type Objective = {
  id: string;
  name: string;
  target: string;
  /** Valor guardado informado; com conta ligada, vale o saldo dela. */
  saved: string;
  target_month: string | null;
  account_id: string | null;
};
export type ObjectiveInput = Omit<Objective, "id">;

export const listObjectives = () => request<Objective[]>("/objectives");
export const createObjective = (input: ObjectiveInput) =>
  postJson<{ id: string }>("/objectives", input);
export const updateObjective = (id: string, input: ObjectiveInput) =>
  request<void>(`/objectives/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const deleteObjective = (id: string) =>
  request<void>(`/objectives/${encodeURIComponent(id)}`, { method: "DELETE" });

/** Patrimônio em reais no fim de cada mês (o mês atual vai até hoje). */
export type NetWorthPoint = {
  month: string;
  /** Ações e fundos pelo custo (preço médio), sem cotação. */
  invested: string;
  holdings: string;
  accounts: string;
  /** Negativo = dívida. */
  cards: string;
  total: string;
};
export const getNetWorthHistory = () => request<NetWorthPoint[]>("/net-worth/history");

export type BackupStatus = { configured: boolean; last_at: string | null };
export const getBackupStatus = () => request<BackupStatus>("/account/backup-status");

export const listGoals = () => request<Goal[]>("/goals");
export const setGoal = (kind: GoalKind, target: string, targetMonth: string | null) =>
  request<void>(`/goals/${kind}`, {
    method: "PUT",
    body: JSON.stringify({ target, target_month: targetMonth }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteGoal = (kind: GoalKind) => request<void>(`/goals/${kind}`, { method: "DELETE" });

export type IncomeEventItem = {
  id: string;
  pay_date: string;
  ex_date: string | null;
  ticker: string;
  kind: IncomeKind;
  amount: string;
  quantity: string | null;
  currency: CurrencyCode;
  /** `auto` = estimado: do anúncio da B3 ou, com `per_share`, do histórico do Yahoo. */
  source: "manual" | "import" | "auto";
  /** Só nos estimados: o bruto antes do IR retido; `amount` é o líquido. */
  gross_amount: string | null;
  /** Por cota (ADR 0023 e 0025): o total acompanha a posição na data com. */
  per_share: string | null;
  /** Provento de ação alugada, repassado por quem a pegou emprestada. */
  reimbursement: boolean;
  import_file_name: string | null;
  created_at: string;
  /** Provento corrigido pela pessoa. */
  edited_at: string | null;
};

/**
 * Proventos estimados a partir dos anúncios públicos da B3, para a carteira em uso. Sai
 * só o código de 4 letras de cada empresa ou fundo.
 */
export const syncAutoIncome = () =>
  request<import("./income-auto").AutoSyncResult>("/income/auto-sync", { method: "POST" });

export type IncomeOverview = {
  summary: IncomeSummary[];
  months: { month: string; currency: CurrencyCode; amount: string }[];
  tickers: {
    ticker: string;
    currency: CurrencyCode;
    last_12_months: string;
    total: string;
    /** % dos proventos de 12 meses sobre o custo atual; null sem posição. */
    /** Os 12 meses fechados pelas cotas de hoje, só o que se repete: base do DY e do YoC. */
    current_12_months: string;
    yield_on_cost: string | null;
    /** Direitos e recibos agrupados (ADR 0029): quanto cada código pagou desde o início. */
    parts?: CodePart[];
    /** Classe do ativo, ou o id da criada pela pessoa; também do já vendido. */
    class_key?: string | null;
  }[];
  outlook: IncomeOutlookMonth[];
  events: IncomeEventItem[];
  announced: IncomeAnnounced[];
};

/** 12 meses de proventos em reais contra os 12 anteriores; `_real`, a preços de `last`. */
export type RealGrowth = {
  first: string;
  last: string;
  before: string;
  now: string;
  pct: string;
  before_real: string;
  now_real: string;
  real_pct: string;
};

export const getRealGrowth = () => request<RealGrowth | null>("/income/real-growth");

/** Fundo cujo último rendimento por cota ficou bem abaixo do de costume (mediana). */
export type IncomeCut = {
  ticker: string;
  month: string;
  paid: string;
  usual: string;
  pct: string;
};

export const getIncomeCuts = () => request<{ items: IncomeCut[] }>("/income/cuts");

/** Provento anunciado na B3, guardado na última busca (valor em reais). */
export type IncomeAnnounced = {
  ticker: string;
  kind: IncomeKind;
  com_date: string;
  pay_date: string;
  /** Bruto por ação ou cota. */
  rate: string;
  /** Estimativa pela quantidade de hoje; nulos quando a data com já passou. */
  quantity: string | null;
  amount: string | null;
};

/** O total (`amount`) ou o valor por cota com a data com (`per_share`); nunca os dois. */
export type IncomeInput = {
  pay_date: string;
  ticker: string;
  kind: IncomeKind;
  amount?: string | null;
  per_share?: string | null;
  currency: CurrencyCode;
  ex_date?: string | null;
  quantity?: string | null;
  /** Imposto retido no exterior (só no total em dólar): o bruto = amount + withheld. */
  withheld?: string | null;
  /** Reembolso de ação alugada (só no total em reais). */
  reimbursement?: boolean;
};

export const getIncome = () => request<IncomeOverview>("/income");

export type IncomeCheckItem = {
  ticker: string;
  currency: CurrencyCode;
  /** missing: o Yahoo tem e não há lançamento; extra: lançado sem par; different: valor. */
  status: "missing" | "extra" | "different";
  ex_date: string | null;
  pay_date: string | null;
  quantity: string | null;
  per_share: string | null;
  expected: string | null;
  recorded: string | null;
  /** Em dólar: antes dos 30% retidos nos EUA (`expected` é o líquido). */
  gross: string | null;
  /** O lançado à mão com total fixo que pode virar por cota (ADR 0025). */
  fix_id: string | null;
};

/**
 * A data com que o Yahoo explica para lançamentos reais (do extrato ou à mão) que vieram
 * sem ela: o valor lançado só bate com uma data-ex. `ids` são os lançamentos do mesmo
 * pagamento; a pessoa aceita todos ou nenhum.
 */
export type IncomeDateChange = {
  ids: string[];
  ticker: string;
  currency: CurrencyCode;
  pay_date: string;
  /** A proposta: o último pregão antes da data-ex do Yahoo. */
  com_date: string;
  /** A data-ex do Yahoo (a data com é o dia útil anterior). */
  ex_date: string;
  /** Em carteira na data com. */
  quantity: string;
  per_share: string;
  expected: string;
  /** Em dólar, quando o lançado bate com o líquido dos 30% retidos nos EUA. */
  gross: string | null;
  recorded: string;
};

export type IncomeCheck = {
  start: string;
  items: IncomeCheckItem[];
  dates: IncomeDateChange[];
  checked: string[];
  failed: string[];
  skipped: string[];
  disclaimer: string;
};

/** Conferência com o Yahoo (opt-in: só os tickers saem). Só leitura. */
export const checkIncomeWithYahoo = (months = 24) =>
  request<IncomeCheck>(`/income/yahoo-check?months=${months}`);

/** Um lançamento de `dates` com a data com que a pessoa viu: o servidor só grava se for a mesma. */
export type DatedChoice = { id: string; com_date: string };

/** `fix`: os `fix_id` que a pessoa viu e deixou marcados; `dated`, as datas com marcadas (separado). */
export type IncomeHistoryInput = {
  months: number;
  add_missing: boolean;
  fix: string[];
  dated?: DatedChoice[];
};
export type IncomeHistoryResult = {
  created: number;
  removed: number;
  corrected: number;
  dated: number;
  failed: string[];
  skipped: string[];
};

/** Grava o que a conferência achou: o que falta vira estimado; o total fixo, por cota. */
export const applyYahooHistory = (body: IncomeHistoryInput) =>
  postJson<IncomeHistoryResult>("/income/yahoo-check", body);

/** Um agrupamento da análise de proventos (tipo, classe ou ativo). */
export type IncomeGroup = {
  key: string;
  currency: CurrencyCode;
  total: string;
  monthly_average: string;
  share_pct: string;
  /** Nulo só na soma das duas moedas ("Tudo"), onde o mesmo mês contaria duas vezes. */
  months_paid: number | null;
  /** Só por ativo: quanto cada código do grupo pagou no período (ADR 0029). */
  parts?: CodePart[];
};

/** Proventos filtrados: totais, média mensal do período, mês a mês e agrupamentos. */
export type IncomeAnalysis = {
  start: string;
  end: string;
  months_count: number;
  totals: { currency: CurrencyCode; total: string; monthly_average: string }[];
  by_month: { month: string; currency: CurrencyCode; amount: string }[];
  by_kind: IncomeGroup[];
  by_class: IncomeGroup[];
  /** `key` vazia = ativos sem setor no cadastro. */
  by_sector: IncomeGroup[];
  by_ticker: IncomeGroup[];
  available_kinds: string[];
  available_classes: string[];
  available_sectors: string[];
  available_tickers: string[];
  /** O período em rendimento normal (`main`) e de subscrição (`subscription`), ADR 0029. */
  by_origin: IncomeGroup[];
  /** Quanto cada código pagou, sem juntar o recibo com o principal. */
  by_code: IncomeGroup[];
  /** Os códigos que têm provento e o principal em que contam (o mesmo, se não agrupado). */
  available_codes: { code: string; main: string }[];
  /** Média móvel de 12 meses de cada mês (sem os meses antes do primeiro provento). */
  rolling_average: { month: string; currency: CurrencyCode; amount: string; months: number }[];
  /** Com `split`: quanto cada grupo pagou em cada mês (só os meses com provento). */
  month_split: { month: string; currency: CurrencyCode; key: string; amount: string }[];
};

/** `query` vem de `analysisQuery` (lib/income-filters.ts). */
export const getIncomeAnalysis = (query: string) =>
  request<IncomeAnalysis>(`/income/analysis?${query}`);
export const createIncome = (input: IncomeInput) => postJson<{ id: string }>("/income", input);
export const updateIncome = (id: string, input: IncomeInput) =>
  request<{ id: string }>(`/income/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
/** Só a data com de um provento recebido (o extrato da B3 não a traz). */
export const setIncomeExDate = (id: string, exDate: string) =>
  request<void>(`/income/${encodeURIComponent(id)}/ex-date`, {
    method: "PUT",
    body: JSON.stringify({ ex_date: exDate }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteIncome = (id: string) =>
  request<void>(`/income/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Classes e metas -------------------------------------------------------------

/** Com `customId`, a classe criada pela pessoa (`assetClass` é a base dela). */
export const setAssetClass = (ticker: string, assetClass: AssetClass, customId?: string | null) =>
  request<{ ticker: string; asset_class: AssetClass }>(`/assets/${encodeURIComponent(ticker)}`, {
    method: "PUT",
    body: JSON.stringify({ asset_class: assetClass, custom_class_id: customId ?? null }),
    headers: { "Content-Type": "application/json" },
  });
export const resetAssetClass = (ticker: string) =>
  request<void>(`/assets/${encodeURIComponent(ticker)}`, { method: "DELETE" });

/** `custom` são as metas das classes criadas, pelo id; somam 100% junto com as fixas. */
export const setTargets = (
  currency: CurrencyCode,
  targets: Partial<Record<AssetClass, string>>,
  custom: Record<string, string> = {},
) =>
  request<void>("/allocation/targets", {
    method: "PUT",
    body: JSON.stringify({ currency, targets, custom_targets: custom }),
    headers: { "Content-Type": "application/json" },
  });

export const createClass = (name: string, currency: CurrencyCode, base: AssetClass) =>
  postJson<CustomClass>("/allocation/classes", { name, currency, base_class: base });
export const renameClass = (id: string, name: string) =>
  request<void>(`/allocation/classes/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify({ name }),
    headers: { "Content-Type": "application/json" },
  });
/** Ativos, investimentos e a meta dela voltam para a classe-base. */
export const deleteClass = (id: string) =>
  request<void>(`/allocation/classes/${encodeURIComponent(id)}`, { method: "DELETE" });

export type AssetGoalKind = "quantity" | "value";
export type MagicBasisKey = "year_average" | "twelve_months" | "last_payment";

/** Uma base de rendimento aplicada à posição de hoje. */
/** Um degrau do número mágico: ter `level` vezes ele (`quantity` cotas). */
export type MagicLevel = {
  level: number;
  quantity: string;
  missing_quantity: string;
  missing_cost: string;
  progress_pct: string;
};

export type MagicBasis = {
  income_per_unit: string;
  magic_number: number | null;
  missing_quantity: string | null;
  missing_cost: string | null;
  /** O que a quantidade de hoje rende por período. */
  income: string;
  progress_pct: string | null;
  /** Quantas cotas por período o rendimento já compra (vezes o número mágico). */
  level: number | null;
  /** Próximo degrau: 1 a 10, depois 15, 20, 25, 50, 100, 150… */
  next_level: MagicLevel | null;
  /** Próximo marco redondo (1–5, 10, 15…), só quando é outro degrau. */
  round_level: MagicLevel | null;
};

export type MagicMonth = {
  month: string;
  income_per_unit: string;
  average_per_unit: string | null;
  magic_number: number | null;
  quantity: string;
};

/** Meta do ativo: `current`, `active` e `missing` na unidade da meta. */
export type AssetGoal = {
  kind: AssetGoalKind;
  steps: { target: string; reached: boolean }[];
  current: string | null;
  active: string | null;
  progress_pct: string | null;
  missing: string | null;
  missing_quantity: string | null;
  missing_cost: string | null;
  done: boolean;
};

export type MagicAsset = {
  ticker: string;
  currency: CurrencyCode;
  asset_class: AssetClass;
  /** A classe criada pela pessoa; a tela preenche com a da posição. */
  custom_class?: Position["custom_class"];
  quantity: string;
  price: string | null;
  price_source: "quote" | "average_cost" | null;
  months_paid: number;
  last_paid_on: string | null;
  bases: Record<MagicBasisKey, MagicBasis | null>;
  months: MagicMonth[];
  goal: AssetGoal | null;
};

export type MagicReport = { quotes_requested: boolean; month: string; assets: MagicAsset[] };

/** Número mágico e metas; com `quotes`, só os códigos saem do computador. */
export const getMagicNumber = (quotes: boolean) =>
  request<MagicReport>(quotes ? "/portfolio/magic-number?quotes=true" : "/portfolio/magic-number");

/** Troca as etapas de um ou vários ativos de uma vez; lista vazia apaga. */
export const setAssetGoals = (tickers: string[], kind: AssetGoalKind, steps: string[]) =>
  request<void>("/portfolio/asset-goals", {
    method: "PUT",
    body: JSON.stringify({ tickers, kind, steps }),
    headers: { "Content-Type": "application/json" },
  });

export const setCeiling = (ticker: string, price: string) =>
  request<{ ticker: string; ceiling_price: string; currency: CurrencyCode }>(
    `/assets/${encodeURIComponent(ticker)}/ceiling`,
    {
      method: "PUT",
      body: JSON.stringify({ price }),
      headers: { "Content-Type": "application/json" },
    },
  );
export const clearCeiling = (ticker: string) =>
  request<void>(`/assets/${encodeURIComponent(ticker)}/ceiling`, { method: "DELETE" });

export const setTickerTargets = (
  currency: CurrencyCode,
  assetClass: AssetClass,
  targets: Partial<Record<string, string>>,
  customId?: string | null,
) =>
  request<void>("/allocation/tickers", {
    method: "PUT",
    body: JSON.stringify({
      currency,
      asset_class: assetClass,
      custom_class_id: customId ?? null,
      targets,
    }),
    headers: { "Content-Type": "application/json" },
  });

export type PlanTicker = {
  ticker: string;
  amount: string;
  current_value: string;
  target_pct: string;
  price: string | null;
  /** Cotas inteiras que cabem no valor (só em reais e com cotação). */
  quantity: string | null;
};

export type PlanItem = {
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  amount: string;
  current_value: string;
  target_pct: string;
  after_pct: string;
  has_ticker_targets: boolean;
  tickers: PlanTicker[];
  above_ceiling: string[];
  /** Com preço teto e sem cotação agora: ficaram de fora (só com cotações). */
  unpriced: string[];
  /** Já passaram do limite por ativo da pessoa: ficam de fora da divisão da classe. */
  over_asset_limit: string[];
  /** Depois do aporte a classe passa do limite de concentração da pessoa. */
  over_class_limit: boolean;
};

export type ConcentrationLimits = { asset_pct: string | null; class_pct: string | null };

/** Limites de concentração da pessoa (% da carteira por ativo e por classe). */
export const getConcentrationLimits = () => request<ConcentrationLimits>("/allocation/limits");

export const putConcentrationLimits = (limits: ConcentrationLimits) =>
  request<ConcentrationLimits>("/allocation/limits", {
    method: "PUT",
    body: JSON.stringify(limits),
    headers: { "Content-Type": "application/json" },
  });

/** Lembrete de rebalancear: por distância da meta (pontos) e por tempo. */
export type RebalanceReminder = {
  distance_points: string | null;
  every_months: number | null;
  reviewed_on: string | null;
  /** Próxima revisão; nula sem intervalo. */
  next_on: string | null;
};

export const getRebalanceReminder = () => request<RebalanceReminder>("/allocation/rebalance");

export const putRebalanceReminder = (
  input: Pick<RebalanceReminder, "distance_points" | "every_months">,
) =>
  request<RebalanceReminder>("/allocation/rebalance", {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const markRebalanceReviewed = () =>
  request<RebalanceReminder>("/allocation/rebalance/reviewed", { method: "POST" });

/** Meta (%) da carteira em uso no exterior (investimentos em dólar); nula sem meta. */
export type RegionTarget = { exterior_pct: string | null };

export const getRegionTarget = () => request<RegionTarget>("/allocation/region");

export const putRegionTarget = (exteriorPct: string | null) =>
  request<RegionTarget>("/allocation/region", {
    method: "PUT",
    body: JSON.stringify({ exterior_pct: exteriorPct }),
    headers: { "Content-Type": "application/json" },
  });

/** Um mês de aporte: o combinado e o dinheiro novo (entradas menos saídas, reserva fora). */
export type ContributionMonth = {
  /** AAAA-MM */
  month: string;
  planned: string | null;
  done: string;
  stocks: string;
  holdings: string;
};

/**
 * 12 meses por moeda até `until` (AAAA-MM; sem ele, o mês atual), ele por último; dólar só
 * com plano ou movimento. `done` é o "aporte do mês" de todas as telas.
 */
export const getContributionPlan = (until?: string) =>
  request<{ currency: CurrencyCode; months: ContributionMonth[] }[]>(
    `/contribution-plan${until ? `?until=${until}` : ""}`,
  );

/** Combina o aporte mensal a partir deste mês; `null` tira o plano. */
export const putContributionPlan = (currency: CurrencyCode, monthlyAmount: string | null) =>
  request<void>("/contribution-plan", {
    method: "PUT",
    body: JSON.stringify({ currency, monthly_amount: monthlyAmount }),
    headers: { "Content-Type": "application/json" },
  });

/** Plano de aporte: o valor vai no corpo (nunca na URL, que aparece em logs). */
export const planContribution = (currency: CurrencyCode, amount: string, quotes: boolean) =>
  postJson<{
    currency: CurrencyCode;
    amount: string;
    quotes_requested: boolean;
    class_limit_pct: string | null;
    asset_limit_pct: string | null;
    items: PlanItem[];
  }>("/allocation/plan", { currency, amount, quotes });

// --- Análise: série de valor e lista de acompanhamento ------------------------

export type ValuePoint = {
  date: string;
  invested: string;
  market_value: string;
  /** Proventos recebidos acumulados até a data. */
  income: string;
  /** Ativos sem fechamento na data (entram pelo custo). */
  without_price: number;
  /** Ganho de capital se vendesse tudo na data: mercado menos aplicado. */
  gain: string;
  /** Ganho em % do aplicado (nulo sem aplicado). */
  gain_pct: string | null;
  /** Dinheiro novo acumulado até a data: compras com custos menos o líquido das vendas. */
  contributed: string;
  /** Só com um ativo filtrado: a quantidade na data. */
  quantity?: string | null;
};

export type ValueHistory = {
  currency: CurrencyCode;
  asset_class: AssetClass | null;
  quotes_requested: boolean;
  points: ValuePoint[];
};

/** De onde veio o resultado: ganho de cada ativo no período (`fim - início - dinheiro novo + proventos`). */
export type Contributions = {
  currency: CurrencyCode;
  year: number | null;
  quotes_requested: boolean;
  start: string | null;
  end: string;
  assets: {
    ticker: string;
    asset_class: AssetClass;
    custom_class?: CustomClassRef | null;
    start: string;
    end: string;
    money_in: string;
    income: string;
    gain: string;
    /** Quanto o ganho passou do CDI e do IPCA, em dinheiro; nulo em dólar ou sem o índice. */
    above_cdi?: string | null;
    above_ipca?: string | null;
  }[];
};

/** Ano (de 31/12 do anterior até 31/12 ou hoje), do fim de uma data até hoje ou desde o começo. */
export const getContributions = (
  currency: CurrencyCode,
  period: number | { since: string } | null,
  quotes: boolean,
) => {
  const params = new URLSearchParams({ currency });
  if (typeof period === "number") params.set("year", String(period));
  else if (period !== null) params.set("since", period.since);
  if (quotes) params.set("quotes", "true");
  return request<Contributions>(`/portfolio/contributions?${params.toString()}`);
};

/** Um ativo numa das datas; `at_cost`: sem preço nela, o valor é o custo. */
export type HoldingOnDay = { quantity: string; value: string; at_cost: boolean };

/** A carteira no fim de `day` ao lado da de hoje. */
export type Snapshot = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  day: string;
  today: string;
  assets: {
    ticker: string;
    asset_class: AssetClass;
    custom_class?: CustomClassRef | null;
    then: HoldingOnDay;
    now: HoldingOnDay;
  }[];
};

export const getSnapshot = (currency: CurrencyCode, day: string, quotes: boolean) => {
  const params = new URLSearchParams({ currency, day });
  if (quotes) params.set("quotes", "true");
  return request<Snapshot>(`/portfolio/snapshot?${params.toString()}`);
};

/** Recalculada do ledger com fechamentos públicos; com `quotes`, só os códigos saem. */
export const getValueHistory = (
  currency: CurrencyCode,
  /** Uma classe: a criada pela pessoa conta separada da base dela. */
  of: { asset_class: AssetClass; custom_class?: CustomClassRef | null } | null,
  quotes: boolean,
  /** Só um ativo (a tela do ativo). */
  ticker?: string,
) => {
  const params = new URLSearchParams({ currency });
  if (of) params.set("asset_class", of.asset_class);
  if (of?.custom_class) params.set("custom_class", of.custom_class.id);
  if (ticker) params.set("ticker", ticker);
  if (quotes) params.set("quotes", "true");
  return request<ValueHistory>(`/portfolio/value-history?${params.toString()}`);
};

/** Índices em base 100 no primeiro ponto (string decimal); `null` sem dado do índice. */
export type ReturnsPoint = {
  date: string;
  portfolio: string;
  /** % abaixo do maior índice até ali (≤ 0). */
  drawdown: string;
  cdi: string | null;
  ipca: string | null;
  ibovespa: string | null;
  /** Dólar em reais (só na carteira em reais). */
  dollar: string | null;
  /** S&P 500 na moeda da carteira. */
  sp500: string | null;
  selic: string | null;
  /** Fundos imobiliários, pela B3. */
  ifix: string | null;
};

export type ReturnsBenchmark =
  "portfolio" | "cdi" | "selic" | "ipca" | "ibovespa" | "ifix" | "dollar" | "sp500";

/** Rentabilidade ponderada no tempo (ADR 0015): aportes e vendas não contam como ganho. */
export type PortfolioReturns = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  /** Carteira inteira em reais: a parte em dólar pela PTAX de venda de cada dia (ADR 0019). */
  combined: boolean;
  /** A série soma a renda fixa e os outros investimentos acompanhados pelo valor (fora a reserva). */
  with_holdings: boolean;
  /** Na carteira inteira, algum dia com dólar ficou sem PTAX: nada sai (`points` vazio). */
  fx_missing: boolean;
  points: ReturnsPoint[];
  /**
   * % de cada mês e de cada ano no histórico inteiro (o CDI ao lado, em real) e o ganho
   * em dinheiro: valorização, vendas e proventos (aporte não conta), com a parte dos proventos.
   */
  months: ({ month: string; portfolio: string; cdi: string | null } & ReturnsGain)[];
  years: ReturnsYear[];
  max_drawdown: string;
  /** % no período (`null` sem dado do índice). */
  totals: Partial<Record<ReturnsBenchmark, string | null>>;
  /** Ganho em dinheiro no período pedido (`null` sem série). */
  period_gain: ReturnsGain | null;
};

/** % do ano da carteira e de cada índice, nos mesmos dias (`null` sem dado do índice). */
export type ReturnsYear = { year: number; portfolio: string; cdi: string | null } & Partial<
  Record<Exclude<ReturnsBenchmark, "portfolio" | "cdi">, string | null>
> &
  ReturnsGain;

/** Ganho em dinheiro (string decimal na moeda da carteira) e a parte dele que veio de proventos. */
export type ReturnsGain = { gain: string; income: string };

/**
 * `since` (AAAA-MM-DD) recomeça o período em 100; com `quotes`, só os códigos saem.
 * `combined` (só em reais): a carteira inteira, com o dólar pela PTAX de cada dia.
 * `fixedIncome`: soma a renda fixa e os outros investimentos (fora a reserva) à bolsa.
 */
export const getReturns = (
  currency: CurrencyCode,
  quotes: boolean,
  since: string | null,
  combined = false,
  fixedIncome = false,
  ticker: string | null = null,
  /** Só uma classe (a criada pela pessoa conta separada da base). */
  of: { asset_class: AssetClass; custom_class?: { id: string } | null } | null = null,
) => {
  const params = new URLSearchParams({ currency });
  if (of) params.set("asset_class", of.asset_class);
  if (of?.custom_class) params.set("custom_class", of.custom_class.id);
  if (ticker) params.set("ticker", ticker);
  if (quotes) params.set("quotes", "true");
  if (since) params.set("since", since);
  if (combined && currency === "BRL") params.set("combined", "true");
  if (fixedIncome) params.set("fixed_income", "true");
  return request<PortfolioReturns>(`/portfolio/returns?${params.toString()}`);
};

export type CloseSuggestion = {
  ticker: string;
  currency: CurrencyCode;
  date: string;
  /** String decimal; `null` quando não há fechamento até 10 dias antes da data. */
  close: string | null;
  /** O pregão de onde veio o preço (o próprio dia ou o último antes dele). */
  close_date: string | null;
};

/**
 * Fechamento público do ativo na data (sugestão do preço no lançamento manual). Sempre
 * busca no provedor (só o código do ativo sai): chamar só com as cotações ligadas ou
 * depois de um clique da pessoa.
 */
export const getClose = (ticker: string, date: string, currency: CurrencyCode) => {
  const params = new URLSearchParams({ ticker: ticker.trim().toUpperCase(), date, currency });
  return request<CloseSuggestion>(`/market/close?${params.toString()}`);
};

/** Proventos por ação e desdobramentos públicos de um ativo, do mais novo ao mais antigo. */
export type AssetPublicHistory = {
  ticker: string;
  currency: CurrencyCode;
  /** Bruto, por ação da época. */
  dividends: { ex_date: string; per_share: string }[];
  /** Ações novas por ação antiga, como fração (4 e 1: cada ação virou 4). */
  splits: { ex_date: string; numerator: string; denominator: string }[];
  /** Total do ano por ação, em ações de hoje (ajustado por desdobramento). */
  years: { year: number; per_share: string; payments: number }[];
  /** Por ação de hoje, com data-ex nos últimos 12 meses; bruto. */
  last_12_months: string;
};

/** O que o fundo imobiliário declarou à CVM no informe mais recente. */
export type FundReport = {
  ticker: string;
  /** Mês do informe (dia 1º). */
  reference: string;
  /** Valor patrimonial por cota, em reais. */
  book_value: string;
  net_worth: string | null;
  holders: number | null;
  /** `null`: sem imóvel pronto para renda (fundo de papel) ou sem o dado. */
  vacancy: FundVacancy | null;
  /** A do trimestre anterior; `null` sem ela. */
  vacancy_before: FundVacancy | null;
};

export type FundVacancy = {
  reference: string;
  percent: string;
  buildings: number;
  doubtful: boolean;
};

/** `usual_month`: o do informe mais novo da maioria dos fundos; antes dele, atrasou. */
export type FundReports = { items: FundReport[]; usual_month: string | null };

/** Só o código do ativo sai (Yahoo): chame com as cotações ligadas ou num clique. */
export const getAssetPublicHistory = (ticker: string, currency: CurrencyCode) =>
  request<AssetPublicHistory>(
    `/market/asset-history?${new URLSearchParams({ ticker, currency }).toString()}`,
  );

/** Informes dos FIIs na CVM (até 100 códigos). Nenhum código sai do computador da API. */
export const getFundReports = (tickers: string[]) =>
  request<FundReports>(
    `/market/fund-reports?${new URLSearchParams(tickers.map((t) => ["ticker", t])).toString()}`,
  );

/** Balanço de uma empresa na CVM, por ação (ou por unit). */
export type CompanyReport = {
  ticker: string;
  /** Último dia do período do balanço. */
  reference: string;
  /** Patrimônio por ação; negativo quando a empresa deve mais do que tem. */
  book_value: string;
  /** Lucro de 12 meses por ação; negativo no prejuízo, `null` sem os 12 meses. */
  profit: string | null;
};

/** Balanços das ações (até 100 códigos). Nenhum código sai do computador da API. */
export const getCompanyReports = (tickers: string[]) =>
  request<{ items: CompanyReport[] }>(
    `/market/company-reports?${new URLSearchParams(tickers.map((t) => ["ticker", t])).toString()}`,
  );

/** Um exercício da empresa inteira, em reais (a parte dos sócios). */
export type CompanyYear = { year: number; equity: string; profit: string };
/** Do mais antigo ao mais novo, até cinco; vazio sem balanço na CVM. */
export const getCompanyHistory = (ticker: string) =>
  request<{ ticker: string; years: CompanyYear[] }>(
    `/market/company-history?ticker=${encodeURIComponent(ticker)}`,
  );

/** Um mês do fundo, na cota de hoje (desdobramentos já ajustados). */
export type FundMonth = {
  /** AAAA-MM. */
  month: string;
  book_value: string;
  /** Último fechamento do mês; `null` sem cotações ou sem preço comparável. */
  price: string | null;
  price_to_book: string | null;
  holders: number | null;
};

export type FundHistory = {
  ticker: string;
  quotes_requested: boolean;
  /** Vazio: a CVM não tem o fundo. */
  months: FundMonth[];
  average_price_to_book: string | null;
};

export type FundAverage = {
  ticker: string;
  average_price_to_book: string | null;
  /** Meses com P/VP que entram na média. */
  months: number;
  /** %, sem contar os rendimentos pagos. */
  book_change_12m: string | null;
};

/** P/VP médio de vários FIIs (até 60 códigos); os preços só com `quotes`. */
export const getFundAverages = (tickers: string[], quotes: boolean) =>
  request<{ items: FundAverage[] }>(
    `/market/fund-averages?${new URLSearchParams([
      ...tickers.map((t) => ["ticker", t]),
      ["quotes", String(quotes)],
    ]).toString()}`,
  );

/** Valor patrimonial e P/VP mês a mês; só com `quotes` o código sai (Yahoo), para os preços. */
export const getFundHistory = (ticker: string, quotes: boolean) =>
  request<FundHistory>(
    `/market/fund-history?${new URLSearchParams({ ticker, quotes: String(quotes) }).toString()}`,
  );

export type WatchItem = {
  ticker: string;
  currency: CurrencyCode;
  ceiling_price: string | null;
  /** P/VP máximo: abaixo dele, a pessoa é avisada. */
  max_price_to_book: string | null;
  note: string | null;
  market_price: string | null;
  /** De quando é a cotação. */
  quote_as_of: string | null;
  day_change_pct: string | null;
  /** (teto − cotação) ÷ teto × 100: positivo = abaixo do teto. */
  ceiling_gap_pct: string | null;
};

export const getWatchlist = (quotes: boolean) =>
  request<{ quotes_requested: boolean; items: WatchItem[] }>(
    quotes ? "/watchlist?quotes=true" : "/watchlist",
  );

/** Por que uma janela de preço não tem número (a API recusa em vez de chutar). */
export type PriceWindowGap = "no_data" | "short_history" | "few_sessions" | "possible_split";

/** Média, mínima e máxima dos fechamentos dos últimos `days` dias corridos (hoje fora). */
export type PriceWindow = {
  days: number;
  average: string | null;
  low: string | null;
  low_date: string | null;
  high: string | null;
  high_date: string | null;
  sessions: number;
  unavailable: PriceWindowGap | null;
};

export type AssetPriceRanges = {
  ticker: string;
  windows: PriceWindow[];
  /** O gráfico pequeno de 30 dias; vazio com um possível desdobramento no período. */
  month_change_pct: string | null;
  month_points: { date: string; close: string }[];
};

export type PriceRanges = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  items: AssetPriceRanges[];
};

/** Variação do preço em `days` dias corridos, até o último fechamento. */
export type PriceChange = {
  days: number;
  change_pct: string | null;
  /** O pregão de onde a conta parte. */
  since: string | null;
  unavailable: PriceWindowGap | null;
};

export type AssetPriceTrend = {
  ticker: string;
  last_close: string;
  last_date: string;
  changes: PriceChange[];
  /** Vazio com um possível desdobramento no período. */
  points: { date: string; close: string }[];
};

export type PriceTrends = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  days: number;
  items: AssetPriceTrend[];
};

/** Gráfico pequeno e variações dos ativos abertos. Só com as cotações ligadas. */
export const getPriceTrends = (currency: CurrencyCode, days: 30 | 90 | 365) =>
  request<PriceTrends>(`/portfolio/price-trends?currency=${currency}&days=${days}&quotes=true`);

/** Faixa de preço dos ativos abertos e acompanhados. Só com `quotes`: sem ele vem vazia. */
export const getPriceRanges = (currency: CurrencyCode, quotes: boolean) =>
  request<PriceRanges>(
    `/portfolio/price-ranges?currency=${currency}${quotes ? "&quotes=true" : ""}`,
  );

export const saveWatchItem = (
  ticker: string,
  input: {
    currency: CurrencyCode;
    ceiling_price: string | null;
    max_price_to_book: string | null;
    note: string | null;
  },
) =>
  request<WatchItem>(`/watchlist/${encodeURIComponent(ticker)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const removeWatchItem = (ticker: string) =>
  request<void>(`/watchlist/${encodeURIComponent(ticker)}`, { method: "DELETE" });

// --- Mercado: indicadores do dia (lista fixa do servidor) -------------------------

export type MarketIndicator = {
  key: string;
  label: string;
  kind: "currency" | "index" | "commodity" | "crypto";
  /** "R$", "US$" ou "pts". */
  unit: string;
  value: string | null;
  day_change_pct: string | null;
  as_of: string | null;
};

/** Dólar, Ibovespa, S&P 500... Nenhum dado seu sai: a lista é do servidor (com opt-in). */
export const getMarketIndicators = () =>
  request<{ items: MarketIndicator[] }>("/market/indicators");

// --- Imposto de renda: apuração mensal (renda variável no Brasil) ----------------

export type TaxPool = "comum" | "fii" | "day_trade";

export type TaxPoolMonth = {
  pool: TaxPool;
  /** Resultado tributável do mês, antes de compensar prejuízo. */
  result: string;
  /** Ganho isento das ações (vendas do mês até o limite). */
  exempt_gain: string;
  loss_before: string;
  loss_used: string;
  loss_after: string;
  taxable: string;
  rate_pct: string;
  tax: string;
};

export type TaxSale = {
  trade_date: string;
  ticker: string;
  /** `direito`: venda de direito de subscrição (15%, operações comuns, caso direitos-001). */
  kind: "acao" | "etf" | "bdr" | "fii" | "direito";
  gross: string;
  profit: string;
  settlement_date: boolean;
  cost_pending: boolean;
  /** Parte casada com compra do mesmo dia (grupo próprio, 20%). */
  day_trade: boolean;
};

export type TaxMonth = {
  /** "AAAA-MM" */
  month: string;
  stock_sales: string;
  stock_exemption_limit: string;
  stock_exempt: boolean;
  pools: TaxPoolMonth[];
  tax_due: string;
  withholding: string;
  /** A parte do `withholding` que veio impressa nas notas de corretagem. */
  withholding_noted: string;
  /** A parte estimada do day trade (1% do resultado positivo de cada dia). */
  withholding_day_trade: string;
  /** Pelas vendas do mês: todas com nota, nenhuma, ou parte. */
  withholding_source: "notes" | "estimated" | "mixed";
  withholding_used: string;
  withholding_left: string;
  carried_in: string;
  darf: string;
  carried_out: string;
  darf_code: string;
  due_date: string | null;
  estimated: boolean;
  /** Alguma venda do mês está com o custo incompleto. */
  cost_pending: boolean;
  /** O imposto pode mudar: custo incompleto neste mês ou num anterior que ele usa. */
  uncertain: boolean;
  /** Grupos cujo prejuízo a compensar, no fim do mês, pode mudar pelo mesmo motivo. */
  doubtful_losses: TaxPool[];
  /** Mês isento com venda de unit: a Receita não tem posição oficial. */
  units_exempt: boolean;
  /** Tem day trade: conferir com a nota (mesma corretora e ordem dos negócios). */
  day_trade: boolean;
  sales: TaxSale[];
  /** Só no mensal: situação do DARF e o pagamento informado (no IRPF vêm nulos). */
  status?: DarfStatus | null;
  payment?: DarfPayment | null;
};

/** `paid_partial`: o principal pago é menor que o DARF calculado hoje. */
export type DarfStatus = "nothing_due" | "due" | "overdue" | "paid" | "paid_partial";

/** O DARF pago, como a pessoa informou (valores da guia; multa e juros não são calculados). */
export type DarfPayment = {
  paid_on: string;
  principal: string;
  fine: string;
  interest: string;
  total: string;
};

export type DarfPaymentInput = {
  paid_on: string;
  principal: string;
  fine?: string;
  interest?: string;
};

export type TaxOutsideSale = {
  trade_date: string;
  ticker: string;
  asset_class: AssetClass;
  currency: CurrencyCode;
  profit: string;
  reason: string;
  day_trade: boolean;
  cost_pending: boolean;
};

/**
 * Venda com o custo incompleto (caso fiscal custos-002). `shortfall`: passou do que havia em
 * carteira (falta uma compra); `cost`: há ação recebida ou direito sem o custo informado.
 */
export type CostGap = { ticker: string; trade_date: string; kind: "shortfall" | "cost" };

/** O de day trade só vem na resposta (o inicial informado ainda não tem campo). */
export type TaxLosses = { comum: string; fii: string; day_trade?: string };

export type MonthlyTax = {
  disclaimer: string;
  /** Limite de isenção das ações vigente hoje (termômetro do mês corrente). */
  stock_exemption_limit_now: string;
  sources: { citation: string; url: string }[];
  opening_losses: TaxLosses;
  months: TaxMonth[];
  outside: TaxOutsideSale[];
  /** Hoje para a API (fuso de São Paulo): limite da data do pagamento do DARF. */
  today: string;
  /** Pagamentos informados de meses fora do relatório (para conferir ou desfazer). */
  payments_outside: { month: string; payment: DarfPayment }[];
  cost_gaps: CostGap[];
};

/** Evento disparado quando um DARF é marcado como pago ou desfeito (o selo do menu relê). */
export const TAX_CHANGED_EVENT = "carteira:tax-changed";

let monthlyInFlight: { generation: number; promise: Promise<MonthlyTax> } | null = null;
let monthlyGeneration = 0;

/**
 * IR mensal (apuração recalculada dos lançamentos). Chamadas ao mesmo tempo na mesma aba
 * (o selo do menu e a aba Imposto) compartilham o mesmo pedido: a API aceita um relatório
 * por pessoa por vez (429). Depois de uma mudança (`invalidateMonthlyTax`), um pedido
 * aberto antes dela não é reaproveitado: o novo sai quando ele terminar (nunca dois
 * ao mesmo tempo).
 */
export function getMonthlyTax(): Promise<MonthlyTax> {
  if (monthlyInFlight && monthlyInFlight.generation === monthlyGeneration) {
    return monthlyInFlight.promise;
  }
  const previous = monthlyInFlight?.promise.catch(() => undefined) ?? Promise.resolve();
  const promise: Promise<MonthlyTax> = previous
    .then(() => request<MonthlyTax>("/tax/monthly"))
    .finally(() => {
      if (monthlyInFlight?.promise === promise) monthlyInFlight = null;
    });
  monthlyInFlight = { generation: monthlyGeneration, promise };
  return promise;
}

/** O imposto pode ter mudado (pagou um DARF, lançou, importou): o próximo pedido é novo. */
export function invalidateMonthlyTax(): void {
  monthlyGeneration += 1;
}

/** Evento disparado quando o histórico muda (lançou, importou, desfez): o imposto pode mudar. */
export const LEDGER_CHANGED_EVENT = "carteira:ledger-changed";

/** Avisa que o histórico mudou: o próximo imposto é calculado de novo e o selo relê. */
export function ledgerChanged(): void {
  invalidateMonthlyTax();
  if (typeof window !== "undefined") window.dispatchEvent(new Event(LEDGER_CHANGED_EVENT));
}

function taxChanged(): void {
  invalidateMonthlyTax();
  if (typeof window !== "undefined") window.dispatchEvent(new Event(TAX_CHANGED_EVENT));
}

/** Marca o DARF do mês ("AAAA-MM") como pago, com a data e os valores da guia. */
export async function payDarf(month: string, input: DarfPaymentInput): Promise<DarfPayment> {
  const saved = await request<DarfPayment>(`/tax/darf/${encodeURIComponent(month)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
  taxChanged();
  return saved;
}

/** Desfaz o pagamento informado do mês. */
export async function unpayDarf(month: string): Promise<void> {
  await request<void>(`/tax/darf/${encodeURIComponent(month)}`, { method: "DELETE" });
  taxChanged();
}

export type SaleSimulationInput = {
  ticker: string;
  quantity: string;
  unit_price: string;
  fees: string;
  currency: CurrencyCode;
};

/** Efeito de uma venda simulada no imposto do mês (o mês com ela menos o mês sem ela). */
export type SaleSimulationTax = {
  month: string;
  /** Negativo: o prejuízo da venda abate o imposto do mês. */
  extra_tax: string;
  net_after_tax: string;
  /** Prejuízo a compensar, por grupo: positivo = sobra mais; negativo = a venda usa. */
  loss_changes: { pool: TaxPool; change: string }[];
  is_stock: boolean;
  stock_sales_before: string;
  stock_sales_after: string;
  stock_exemption_limit: string;
  stock_exempt: boolean;
  /** Há lucro isento de ações no mês, com a venda. */
  exempt: boolean;
  /** Havia lucro isento de ações no mês, e com a venda deixa de ser. */
  loses_exemption: boolean;
  unit_exempt: boolean;
  /** Alguma data pode ser a da liquidação (extrato), não a do pregão. */
  estimated: boolean;
  /** O mês depende de uma venda com o custo incompleto. */
  uncertain: boolean;
  /** Uma parte da venda ficou fora da conta do imposto (motivo em `tax_note`). */
  partial: boolean;
  /** DARF do mês inteiro, com a venda. */
  darf: string;
  carried_out: string;
  due_date: string | null;
};

export type SaleSimulation = {
  ticker: string;
  currency: CurrencyCode;
  trade_date: string;
  quantity: string;
  quantity_left: string;
  gross: string;
  proceeds: string;
  cost_basis: string;
  profit: string;
  day_trade: boolean;
  cost_pending: boolean;
  tax: SaleSimulationTax | null;
  tax_note: string | null;
  disclaimer: string;
};

/** "E se eu vender?": resultado e imposto de uma venda de hoje. Não grava nada. */
export const simulateSale = (input: SaleSimulationInput) =>
  request<SaleSimulation>("/tax/simulate-sale", {
    method: "POST",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

/** Uma posição no negativo e o que vendê-la hoje faria no imposto do mês. */
export type LossUseItem = {
  ticker: string;
  pool: TaxPool;
  /** Sem sinal. */
  loss: string;
  cost_pending: boolean;
  tax: SaleSimulationTax;
};

/** Prejuízo que pode ser usado (ideia A3): só simula, com as cotações que a tela já tem. */
export const getLossUse = (prices: { ticker: string; unit_price: string }[]) =>
  request<{ items: LossUseItem[]; disclaimer: string }>("/tax/loss-use", {
    method: "POST",
    body: JSON.stringify({ prices }),
    headers: { "Content-Type": "application/json" },
  });

/** Prejuízo a compensar de antes do primeiro lançamento, por grupo. */
export const setOpeningLosses = (losses: TaxLosses) =>
  request<TaxLosses & { disclaimer: string }>("/tax/opening-losses", {
    method: "PUT",
    body: JSON.stringify(losses),
    headers: { "Content-Type": "application/json" },
  });

// --- Imposto de renda: declaração anual (IRPF) --------------------------------------

export type IrpfAsset = {
  ticker: string;
  asset_class: AssetClass;
  /** "03.01"; null quando a tabela do ano não foi conferida. */
  code: string | null;
  code_label: string | null;
  quantity_before: string;
  cost_before: string;
  quantity: string;
  cost: string;
  description: string;
  cost_pending: boolean;
  /** Negócio do extrato com data de liquidação logo depois de 31/12. */
  estimated: boolean;
  /** Aviso do tipo de ativo (Fiagro, FI-Infra, ETF de renda fixa). */
  note: string | null;
  /** Do cadastro do ativo; `null` = preencher em Cadastro. */
  cnpj: string | null;
  legal_name: string | null;
  administrator: string | null;
  /** Proventos do ano nos códigos do cartão Rendimentos (09, 99, 10, 18). */
  income: { sheet: string | null; code: string | null; label: string | null; amount: string }[];
  /** Por ano, até o ano pedido: quantidade e custo em 31/12 e proventos recebidos. */
  history: IrpfYear[];
};

export type IrpfYear = { year: number; quantity: string; cost: string; income: string };

export type IrpfPending = {
  name: string;
  asset_class: AssetClass;
  currency: CurrencyCode;
  code_hint: string | null;
  reason: string;
  quantity: string | null;
  cost: string | null;
  /** Valor aplicado em 31/12 do ano anterior e do ano (renda fixa e Tesouro, dúvida 11). */
  invested_before: string | null;
  invested: string | null;
  /** JCP creditado no ano e pago no seguinte: valor a receber em 31/12 (dúvida 30). */
  receivable: string | null;
  /** Falta uma compra ou um custo: a posição pode estar errada. */
  cost_pending: boolean;
};

export type IrpfIncomeGroup = {
  sheet: string | null;
  code: string | null;
  label: string | null;
  items: { ticker: string; amount: string }[];
  total: string;
};

export type Irpf = {
  disclaimer: string;
  year: number;
  years: number[];
  codes_confirmed: boolean;
  sources: { citation: string; url: string }[];
  assets: IrpfAsset[];
  pending: IrpfPending[];
  income: {
    dividends: IrpfIncomeGroup;
    fii_income: IrpfIncomeGroup;
    jcp: IrpfIncomeGroup;
    bonus: IrpfIncomeGroup;
    exempt_stock_gains: {
      sheet: string | null;
      code: string | null;
      label: string | null;
      amount: string;
      /** Alguma venda de ação de um mês isento está sem todo o custo. */
      uncertain: boolean;
    };
  };
  other_income: {
    ticker: string;
    kind: string;
    currency: CurrencyCode;
    amount: string;
    reason: string;
  }[];
  months: TaxMonth[];
  /** As que mexem neste ano: do ano, de antes e as seguintes em que falta uma compra. */
  cost_gaps: CostGap[];
  losses_end: TaxLosses;
  /** Grupos em que esse prejuízo ainda pode mudar. */
  doubtful_losses: TaxPool[];
  withholding_left_end: string;
  /** JCP creditado (aprovação da B3) num ano e pago no outro: entra no ano do crédito. */
  jcp_moved: { ticker: string; pay_date: string; credit_date: string; amount: string }[];
  /** Avisos de altas rendas (Lei 15.270/2025): retenção de dividendos e IRPFM. */
  high_income: IrpfHighIncome;
  /** Aluguel de ações de quem emprestou, no ano (dúvida 23); null sem notas de aluguel. */
  lending?: IrpfLending | null;
};

export type IrpfLending = {
  settlements: number;
  gross: string;
  withheld: string;
  net: string;
  reason: string;
};

export type IrpfHighIncome = {
  /** Meses em que a mesma empresa pagou mais de R$ 50 mil de dividendos. */
  withholding: { payer: string; month: string; total: string; withholding: string }[];
  /** Parte da carteira na base do IRPFM; `rate` em % ("5.00"). */
  minimum_tax: { base: string; threshold: string; rate: string } | null;
};

/** O que vai para a declaração do ano (sem `year`, o ano anterior). */
export const getIrpf = (year: number | null) =>
  request<Irpf>(year === null ? "/tax/irpf" : `/tax/irpf?year=${year}`);

export type ForeignSale = {
  date: string;
  ticker: string;
  quantity: string;
  proceeds_usd: string;
  proceeds_brl: string;
  cost_usd: string;
  cost_brl: string;
  profit_usd: string;
  profit_brl: string;
  ptax: string;
  ptax_date: string;
  cost_pending: boolean;
};

export type ForeignIncome = {
  date: string;
  ticker: string;
  kind: string;
  gross_usd: string;
  gross_brl: string;
  withheld_usd: string;
  withheld_brl: string;
  withheld_known: boolean;
  ptax: string;
  ptax_date: string;
  ptax_buy: string | null;
  ptax_buy_date: string | null;
  credit: string;
};

export type ForeignTotals = {
  result_usd: string;
  result_brl: string;
  loss_before: string;
  base: string;
  loss_after: string;
  tax_before_credit: string;
  credit: string;
  tax_due: string;
};

/** Bem do exterior para Bens e Direitos: custo de cada compra pela PTAX de venda do dia. */
export type ForeignHolding = {
  ticker: string;
  asset_class: AssetClass;
  group: string | null;
  code: string | null;
  code_label: string | null;
  country: string;
  quantity_before: string;
  cost_before_usd: string;
  cost_before_brl: string;
  quantity: string;
  cost_usd: string;
  cost_brl: string;
  description: string;
  cost_pending: boolean;
};

/** Apuração anual do exterior (Lei 14.754/2023), em dólar e em reais. */
export type ForeignTax = {
  disclaimer: string;
  year: number;
  years: number[];
  rate_pct: string;
  unavailable: string | null;
  sources: { citation: string; url: string }[];
  notes: string[];
  sales: ForeignSale[];
  income: ForeignIncome[];
  totals: ForeignTotals | null;
  holdings: ForeignHolding[];
  codes_confirmed: boolean;
  skipped: { ticker: string; reason: string }[];
  cost_gaps: CostGap[];
};

/** Exterior do ano (sem `year`, o ano anterior, a partir de 2024). */
export const getForeignTax = (year: number | null) =>
  request<ForeignTax>(year === null ? "/tax/foreign" : `/tax/foreign?year=${year}`);

// --- Verificação em duas etapas -------------------------------------------------

export type TwoFactorStatus = { enabled: boolean; recovery_codes_left: number };
export type TwoFactorSetup = { secret: string; qr_data_uri: string };

export const getTwoFactor = () => request<TwoFactorStatus>("/account/2fa");
export const setupTwoFactor = (password: string) =>
  postJson<TwoFactorSetup>("/account/2fa/setup", { password });
export const enableTwoFactor = (code: string) =>
  postJson<{ recovery_codes: string[] }>("/account/2fa/enable", { code });
export const disableTwoFactor = (password: string, code: string) =>
  postJson<void>("/account/2fa/disable", { password, code });
export const newRecoveryCodes = (password: string, code: string) =>
  postJson<{ recovery_codes: string[] }>("/account/2fa/recovery-codes", { password, code });

// --- Passkeys (ADR 0022) ---------------------------------------------------------

export type Passkey = {
  id: string;
  name: string;
  created_at: string;
  last_used_at: string | null;
  backed_up: boolean;
};
/** `publicKey` em JSON (base64url); `lib/passkeys.ts` converte para o navegador. */
export type PasskeyOptions = { publicKey: Record<string, unknown> };

export const listPasskeys = () => request<Passkey[]>("/account/passkeys");
/** Reautenticação (senha e, com o 2FA, o código) e o desafio do cadastro. */
export const passkeyRegistrationOptions = (password: string, code?: string) =>
  postJson<PasskeyOptions>("/account/passkeys/options", code ? { password, code } : { password });
export const addPasskey = (name: string, credential: Record<string, unknown>) =>
  postJson<Passkey>("/account/passkeys", { name, credential });
export const renamePasskey = (id: string, name: string) =>
  request<Passkey>(`/account/passkeys/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ name }),
    headers: { "Content-Type": "application/json" },
  });
export const removePasskey = (id: string, password: string, code?: string) =>
  postJson<void>(
    `/account/passkeys/${encodeURIComponent(id)}/remove`,
    code ? { password, code } : { password },
  );
export const passkeyLoginOptions = () => postJson<PasskeyOptions>("/auth/passkey/options", {});
export const loginWithPasskey = (credential: Record<string, unknown>) =>
  postJson<Account>("/auth/passkey", { credential });

// --- Avisos no celular (ADR 0038) ---------------------------------------------------

export type PhoneDevice = {
  id: string;
  label: string | null;
  /** Avisa também preço teto e P/VP (os códigos vão ao provedor de cotações). */
  prices: boolean;
  created_at: string;
  /** SHA-256 do endereço, para reconhecer este aparelho. */
  fingerprint: string;
};
export type PhoneNotices = {
  public_key: string;
  /** O aviso pode dizer quem deve e quanto, em todos os aparelhos da pessoa. */
  details: boolean;
  dollar_below: string | null;
  devices: PhoneDevice[];
};

export const getPhoneNotices = () => request<PhoneNotices>("/phone-notices");
export const savePhoneDevice = (endpoint: string, prices: boolean) =>
  request<{ delivered: boolean }>("/phone-notices/device", {
    method: "PUT",
    body: JSON.stringify({ endpoint, prices }),
    headers: { "Content-Type": "application/json" },
  });
export const setNoticeDetails = (details: boolean) =>
  request<void>("/phone-notices/details", {
    method: "PUT",
    body: JSON.stringify({ details }),
    headers: { "Content-Type": "application/json" },
  });
export const removePhoneDevice = (id: string) =>
  request<void>(`/phone-notices/device/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Aparelhos conectados ---------------------------------------------------------

export type DeviceSession = {
  id: string;
  /** Rótulo de lista fixa ("Chrome no Windows"); nulo quando não deu para saber. */
  device: string | null;
  created_at: string;
  /** Com até uma hora de atraso. */
  last_seen_at: string;
  expires_at: string;
  current: boolean;
};

export const getSessions = () => request<DeviceSession[]>("/account/sessions");

/** Desconecta um aparelho da lista; pede a senha e, com o 2FA ligado, um código. */
export const revokeSession = (id: string, password: string, code?: string) =>
  postJson<void>(`/account/sessions/${encodeURIComponent(id)}/revoke`, {
    password,
    code: code || undefined,
  });

// --- Atividade da conta ----------------------------------------------------------

export type ActivityItem = { id: string; action: string; detail: string; created_at: string };

export const getActivity = () => request<ActivityItem[]>("/account/activity");

// --- Renda fixa e outros ---------------------------------------------------------

export type HoldingEntryKind = "deposit" | "withdrawal" | "balance" | "close";

export type Holding = {
  id: string;
  name: string;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  currency: CurrencyCode;
  institution: string | null;
  is_emergency_reserve: boolean;
  /** Criado pela importação do extrato da B3. */
  imported: boolean;
  current_value: string;
  deposits: string;
  withdrawals: string;
  yield_amount: string;
  /** Rendimento sobre o total aportado; null sem aportes. */
  yield_pct: string | null;
  /** Data do último saldo informado. */
  as_of: string | null;
  closed: boolean;
  entries: number;
  /** Resgate sem aplicação conhecida (extrato do meio do histórico): rendimento desconhecido. */
  incomplete: boolean;
  /** Vencimento informado pela pessoa. */
  maturity_date: string | null;
  /** Taxa combinada, em texto ("110% do CDI"); o app não calcula com ela. */
  rate_label: string | null;
  /** Indexador para a projeção na curva (ADR 0020). */
  indexer?: HoldingIndexer | null;
  /** Título do Tesouro ligado (o vencimento é `maturity_date`) e quantidade. */
  treasury?: HoldingTreasury | null;
  /** Tributação para o líquido estimado (no Tesouro, a tabela regressiva vale sem informar). */
  tax_regime?: TaxRegime | null;
  /** Previdência privada: o plano e como o resgate é tributado (nulo = ainda não escolheu). */
  pension_plan?: PensionPlan | null;
  pension_regime?: PensionRegime | null;
  /** Estimativa bruta, antes do IR (só na lista e no detalhe de /holdings). */
  projection?: HoldingProjection | null;
  /** Valor de hoje pelo PU de resgate do Tesouro × quantidade (só com cotações ligadas). */
  treasury_quote?: TreasuryQuote | null;
  /** Fundo no informe diário da CVM: CNPJ e quantas cotas. */
  fund?: HoldingFund | null;
  /** Cota publicada × cotas (só com cotações ligadas), antes do IR. */
  fund_quote?: { value: string; quota: string; base_date: string } | null;
};

export type HoldingFund = { cnpj: string; quotas: string };

export type PensionPlan = "pgbl" | "vgbl";
export type PensionRegime = "progressive" | "regressive";
type LegalSource = { citation: string; url: string };
export type PensionPlanSummary = {
  id: string;
  name: string;
  plan: PensionPlan;
  regime: PensionRegime | null;
  current_value: string;
  /** Soma dos aportes registrados (o saldo de partida não conta). */
  contributed: string;
  contributed_year: string;
  /** Aportes por alíquota da tabela regressiva; nulo na progressiva ou depois de um resgate. */
  brackets: { pct: string; amount: string }[] | null;
  next_drop: { date: string; pct: string; amount: string } | null;
};
export type Pension = {
  year: number;
  /** Quanto do rendimento tributável o PGBL abate, em % ("12"). */
  deduction_pct: string;
  /** Último dia útil do ano. */
  last_day: string;
  pgbl_year: string;
  plans: PensionPlanSummary[];
  sources: LegalSource[];
  disclaimer: string;
};
export type PensionRoom = { limit: string; contributed: string; room: string; excess: string };
export const getPension = () => request<Pension>("/pension");
/** Quanto do PGBL ainda abate. O rendimento vai no corpo e não é guardado. */
export const getPensionRoom = (taxable_income: string) =>
  postJson<PensionRoom>("/pension/deduction", { taxable_income });

type ReturnWindow = { year: number; start: string; end: string };
/** Datas do ano no imposto de renda. */
export type YearDates = {
  /** Até quando as fontes entregam o informe de rendimentos. */
  statements_due: string;
  return_year: number;
  /** Nulo enquanto a Receita não divulga o período. */
  window: ReturnWindow | null;
  previous: ReturnWindow | null;
  pension_last_day: string;
  sources: LegalSource[];
};
export const getYearDates = () => request<YearDates>("/tax/year-dates");

export type HoldingProjection = {
  /** Na curva, hoje. */
  value_today: string | null;
  /** No vencimento, se ainda por vir. */
  at_maturity: string | null;
  /** Taxa anual equivalente pela premissa. */
  annual_pct: string | null;
  /** Resgate total estimado hoje e no vencimento, com a tributação (caso rf-001). */
  net_today?: HoldingNet | null;
  net_at_maturity?: HoldingNet | null;
};

export type HoldingNet = { iof: string; income_tax: string; net: string };

export type TreasuryQuote = {
  value: string;
  unit_price: string;
  rate: string | null;
  base_date: string;
};

/** Premissas da projeção: CDI e Selic médios recentes anualizados e IPCA de 12 meses. */
export type CurvePremises = {
  cdi_annual_pct: string | null;
  cdi_days: number;
  ipca_12m_pct: string | null;
  ipca_until: string | null;
  selic_annual_pct?: string | null;
  selic_days?: number;
};

export type HoldingEntryItem = {
  id: string;
  entry_date: string;
  kind: HoldingEntryKind;
  amount: string;
  imported: boolean;
  created_at: string;
};

export type MonthYield = {
  month: string;
  amount: string;
  /** % do mês (Simple Dietz); null sem saldo informado no mês. */
  pct: string | null;
  known: boolean;
};

/** Rendimento contra o CDI nos mesmos dias (de um saldo informado a outro). */
export type CdiComparison = {
  start: string;
  end: string;
  yield_pct: string;
  cdi_pct: string;
  /** null quando o CDI do período não é positivo. */
  pct_of_cdi: string | null;
};

export type HoldingVsCdi = {
  /** Do penúltimo ao último saldo informado. */
  last: CdiComparison | null;
  /** Períodos que terminam nos últimos 365 dias, encadeados. */
  twelve_months: CdiComparison | null;
};

export type HoldingDetail = {
  holding: Holding;
  entries: HoldingEntryItem[];
  monthly: MonthYield[];
  /** Só em reais, com saldos informados e o CDI disponível. */
  vs_cdi: HoldingVsCdi | null;
  /** Premissas da projeção, quando o indexador usa CDI ou IPCA. */
  premises?: CurvePremises | null;
  /** Curva da taxa desde a aplicação e os valores reais; nula sem indexador. */
  growth?: HoldingGrowth | null;
};

export type RealPoint = {
  day: string;
  value: string;
  source: "balance" | "treasury";
  /** A curva no mesmo dia; nula depois do vencimento. */
  projected: string | null;
  gap: string | null;
  gap_pct: string | null;
};
export type HoldingGrowth = {
  /** Depois deste dia, os pontos são projeção. */
  today: string;
  points: { day: string; value: string }[];
  reals: RealPoint[];
  /** Preço do Tesouro no fim de cada mês, desde a última compra; vazio sem cotações. */
  market: RealPoint[];
};

export type HoldingInput = {
  name: string;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; nula tira. */
  custom_class_id?: string | null;
  currency: CurrencyCode;
  institution: string | null;
  is_emergency_reserve: boolean;
  maturity_date?: string | null;
  rate_label?: string | null;
  indexer?: HoldingIndexer | null;
  treasury?: HoldingTreasury | null;
  tax_regime?: TaxRegime | null;
  pension_plan?: PensionPlan | null;
  pension_regime?: PensionRegime | null;
  fund?: HoldingFund | null;
  first_entry?: { entry_date: string; kind: "deposit" | "balance"; amount: string } | null;
};

export type HoldingEntryInput = { entry_date: string; kind: HoldingEntryKind; amount: string };

export const listHoldings = () => request<Holding[]>("/holdings");
/** Com `quotes`, o valor do título do Tesouro ligado (o arquivo público inteiro é baixado). */
export const getHolding = (id: string, quotes = false) =>
  request<HoldingDetail>(`/holdings/${encodeURIComponent(id)}${quotes ? "?quotes=true" : ""}`);
export const createHolding = (input: HoldingInput) => postJson<{ id: string }>("/holdings", input);
export const updateHolding = (id: string, input: HoldingInput) =>
  request<void>(`/holdings/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const deleteHolding = (id: string) =>
  request<void>(`/holdings/${encodeURIComponent(id)}`, { method: "DELETE" });
export const addHoldingEntry = (id: string, input: HoldingEntryInput) =>
  postJson<{ id: string }>(`/holdings/${encodeURIComponent(id)}/entries`, input);
export const deleteHoldingEntry = (id: string, entryId: string) =>
  request<void>(`/holdings/${encodeURIComponent(id)}/entries/${encodeURIComponent(entryId)}`, {
    method: "DELETE",
  });

// --- Reserva de emergência -------------------------------------------------------

export type ReserveOverview = {
  currency: CurrencyCode;
  current_value: string;
  deposits: string;
  yield_total: string;
  yield_12_months: string;
  last_known: MonthYield | null;
  monthly: MonthYield[];
  goal: { monthly_cost: string; months: number; target: string } | null;
  months_covered: string | null;
  holdings: number;
  /** Parte da reserva que só vence depois de hoje. */
  locked_value: string;
  /** 12 meses contra o CDI (média ponderada pelo valor) e o de cada investimento. */
  cdi: {
    pct_of_cdi: string | null;
    holdings: { holding_id: string; vs_cdi: HoldingVsCdi }[];
  } | null;
};

export const getReserve = () => request<ReserveOverview[]>("/reserve");
export const setReserveGoal = (currency: CurrencyCode, monthlyCost: string, months: number) =>
  request<void>(`/reserve/goal/${currency}`, {
    method: "PUT",
    body: JSON.stringify({ monthly_cost: monthlyCost, months }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteReserveGoal = (currency: CurrencyCode) =>
  request<void>(`/reserve/goal/${currency}`, { method: "DELETE" });

// --- Eventos da B3 ---------------------------------------------------------------

export type CorporateEventKind =
  "split" | "reverse_split" | "bonus" | "subscription" | "amortization";

export type CorporateEventItem = {
  id: string;
  event_date: string;
  ticker: string;
  kind: CorporateEventKind;
  quantity: string;
  currency: CurrencyCode;
  /** Custo por ação; na amortização, a devolução de capital por cota. */
  unit_cost: string | null;
  cost_pending: boolean;
  manual: boolean;
  import_file_name: string | null;
  created_at: string;
};

export type CorporateEventInput = {
  event_date: string;
  ticker: string;
  kind: CorporateEventKind;
  quantity: string;
  currency: CurrencyCode;
  unit_cost?: string | null;
};

export const listCorporateEvents = () => request<CorporateEventItem[]>("/corporate-events");
export const createCorporateEvent = (input: CorporateEventInput) =>
  postJson<{ id: string }>("/corporate-events", input);
export const updateCorporateEvent = (id: string, input: CorporateEventInput) =>
  request<{ id: string }>(`/corporate-events/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const setEventCost = (id: string, unitCost: string | null) =>
  request<void>(`/corporate-events/${encodeURIComponent(id)}/cost`, {
    method: "PUT",
    body: JSON.stringify({ unit_cost: unitCost }),
    headers: { "Content-Type": "application/json" },
  });
/** Evento público que falta na carteira (ADR 0031); nada foi gravado. */
export type MissingEvent = {
  ticker: string;
  ex_date: string;
  kind: "split" | "reverse_split" | "bonus";
  /** O tipo veio da B3; senão, é um palpite pela proporção. */
  sure: boolean;
  currency: CurrencyCode;
  /** Posição na véspera da data-ex. */
  held: string;
  /** Ações inteiras a lançar; no grupamento, a nova quantidade. */
  quantity: string;
  /** A conta com a fração. */
  exact: string;
};

export type EventSearch = {
  items: MissingEvent[];
  failed: string[];
  skipped: string[];
  official: boolean;
};

export const searchCorporateEvents = () => request<EventSearch>("/corporate-events/search");

export const deleteCorporateEvent = (id: string) =>
  request<void>(`/corporate-events/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Carteiras (ADR 0009) ------------------------------------------------------

/** Uma carteira da pessoa; a principal é a do imposto e da reserva. */
export type PortfolioInfo = {
  id: string;
  name: string;
  is_main: boolean;
  /** Ativos distintos com negócio ou evento. */
  assets: number;
  created_at: string;
};

export const listPortfolios = () => request<PortfolioInfo[]>("/portfolios");
export const createPortfolio = (name: string) => postJson<PortfolioInfo>("/portfolios", { name });
export const renamePortfolio = (id: string, name: string) =>
  request<PortfolioInfo>(`/portfolios/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ name }),
    headers: { "Content-Type": "application/json" },
  });
/** Torna a principal: o imposto passa a ser calculado nela. */
export const makeMainPortfolio = (id: string) =>
  postJson<PortfolioInfo>(`/portfolios/${encodeURIComponent(id)}/main`, {});
/** Apaga a carteira e tudo dela (a principal não pode); pede a senha e, com o 2FA, um código. */
export const deletePortfolio = (id: string, password: string, code?: string) =>
  request<void>(`/portfolios/${encodeURIComponent(id)}`, {
    method: "DELETE",
    body: JSON.stringify({ password, code: code || undefined }),
    headers: { "Content-Type": "application/json" },
  });

// Cadastro dos ativos (plano 2026-11-28-asset-distribution, ADR 0012).
export type AssetProfile = {
  ticker: string;
  asset_class: AssetClass;
  currency: CurrencyCode;
  sector: string | null;
  segment: string | null;
  manager: string | null;
  administrator: string | null;
  region: "nacional" | "internacional";
  /** A região veio da regra automática (classe e moeda), não de uma escolha. */
  region_auto: boolean;
  /** CNPJ da empresa ou do fundo (14 posições, sem pontuação), para a ficha do IRPF. */
  cnpj: string | null;
  /** Razão social (nome da fonte pagadora na declaração). */
  legal_name: string | null;
  /** Anotações livres da pessoa sobre o ativo (até 1000 caracteres). */
  notes?: string | null;
  /** Taxa de administração ao ano (%), digitada pela pessoa. */
  annual_fee_pct?: string | null;
  /** Categoria com o nome que a pessoa quiser: só agrupa a distribuição (imposto e metas seguem a classe). */
  category?: string | null;
};
export type AssetProfileInput = {
  category: string | null;
  sector: string | null;
  segment: string | null;
  manager: string | null;
  administrator: string | null;
  /** `null` = automática. */
  region: "nacional" | "internacional" | null;
  cnpj?: string | null;
  legal_name?: string | null;
};
export type ProfileSuggestion = {
  /** Ações com setor e segmento novos (B3). */
  filled: number;
  /** Ações, BDRs, stocks e REITs que nem a B3 nem o Yahoo responderam. */
  failed: string[];
  /** Ações, BDRs, stocks e REITs com setor e segmento novos (Yahoo). */
  companies_filled: number;
  /** FIIs e ETFs com gestora e administrador novos (dados abertos da CVM). */
  funds_filled: number;
  funds_failed: string[];
  /** FIIs, Fiagros, ETFs e cripto com setor e segmento novos, da lista fixa (nada sai). */
  known_filled: number;
};
export const getAssetProfiles = () => request<AssetProfile[]>("/assets/profiles");
/** Um ativo, também o já vendido (404 se nunca esteve na carteira). */
export const getAssetProfile = (ticker: string) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/profile`);
/** Só as anotações; texto vazio apaga. */
export const saveAssetNotes = (ticker: string, notes: string) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/notes`, {
    method: "PUT",
    body: JSON.stringify({ notes }),
    headers: { "Content-Type": "application/json" },
  });
/** Só a taxa de administração ao ano; `null` apaga. */
export const saveAssetFee = (ticker: string, annualFeePct: string | null) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/fee`, {
    method: "PUT",
    body: JSON.stringify({ annual_fee_pct: annualFeePct }),
    headers: { "Content-Type": "application/json" },
  });
export const saveAssetProfile = (ticker: string, input: AssetProfileInput) =>
  request<AssetProfile>(`/assets/${encodeURIComponent(ticker)}/profile`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
/** Vários ativos de uma vez, tudo ou nada. Cada item leva o cadastro completo do ativo
 * (o editor manda o salvo com as mudanças por cima): campo vazio apaga. */
export const saveAssetProfiles = (items: (AssetProfileInput & { ticker: string })[]) =>
  request<AssetProfile[]>("/assets/profiles", {
    method: "PUT",
    body: JSON.stringify({ items }),
    headers: { "Content-Type": "application/json" },
  });
export const clearAssetProfile = (ticker: string) =>
  request<void>(`/assets/${encodeURIComponent(ticker)}/profile`, { method: "DELETE" });
/** `cvm`: só a lista fixa e os dados abertos da CVM (nada sai do computador). `todas`:
 * também a B3 e o Yahoo, que recebem só os códigos (no clique ou com as cotações ligadas). */
export const suggestAssetProfiles = (sources: "todas" | "cvm") =>
  postJson<ProfileSuggestion>(`/assets/profiles/suggest?sources=${sources}`, {});

// Troca de código (de-para), ADR 0013: o mesmo papel com outro código, 1 para 1.
export type TickerAlias = { old: string; new: string };
export const listTickerAliases = () => request<TickerAlias[]>("/assets/aliases");
export const addTickerAlias = (old: string, newTicker: string) =>
  request<TickerAlias & { rows: number; twins: number }>("/assets/aliases", {
    method: "PUT",
    body: JSON.stringify({ old, new: newTicker }),
    headers: { "Content-Type": "application/json" },
  });
export const removeTickerAlias = (old: string) =>
  request<void>(`/assets/aliases/${encodeURIComponent(old)}`, { method: "DELETE" });

// Códigos agrupados nos proventos (ADR 0029): HGLG13 conta com HGLG11.
export const listAssetGroups = () => request<AssetGroup[]>("/assets/groups");
export const setAssetGroup = (ticker: string, parent: string) =>
  request<AssetGroup>(`/assets/groups/${encodeURIComponent(ticker)}`, {
    method: "PUT",
    body: JSON.stringify({ parent }),
    headers: { "Content-Type": "application/json" },
  });
export const removeAssetGroup = (ticker: string) =>
  request<void>(`/assets/groups/${encodeURIComponent(ticker)}`, { method: "DELETE" });

// --- Finanças (ADR 0014) ---------------------------------------------------------

export type FinanceAccount = {
  id: string;
  name: string;
  institution: string;
  kind: "checking" | "savings" | "cash" | "credit_card";
  currency: CurrencyCode;
  opening_balance: string;
  opening_date: string;
  last4: string | null;
  balance: string;
  bank_balance: string | null;
  bank_balance_date: string | null;
  archived: boolean;
  transactions: number;
  /** Cartão: dias de fechamento e vencimento, limite e a conta que paga a fatura. */
  closing_day: number | null;
  due_day: number | null;
  credit_limit: string | null;
  payment_account_id: string | null;
};

export type FinanceAccountInput = {
  name: string;
  institution: string;
  kind: string;
  currency: CurrencyCode;
  opening_balance: string;
  opening_date: string;
  number?: string | null;
  /** Esquecer o número guardado (digitado errado ou conta trocada). */
  clear_number?: boolean;
  archived?: boolean;
  closing_day?: number | null;
  due_day?: number | null;
  credit_limit?: string | null;
  payment_account_id?: string | null;
};

/** Colunas da planilha (CSV/XLSX), pelo nome do cabeçalho. */
export type TableMapping = {
  date: string;
  description: string;
  amount?: string | null;
  debit?: string | null;
  credit?: string | null;
  identifier?: string | null;
  date_format: "dmy" | "ymd";
  invert: boolean;
  /** Da planilha da própria pessoa: o que ela já anotou de cada compra. */
  category?: string | null;
  subcategory?: string | null;
  title?: string | null;
  installment?: string | null;
  installments?: string | null;
};

export type FinanceTransaction = {
  id: string;
  account_id: string;
  posted_on: string;
  amount: string;
  currency: CurrencyCode;
  description: string;
  /** O nome que a pessoa deu; `null` = vale a descrição do banco. */
  title: string | null;
  note: string | null;
  category_id: string | null;
  /** `auto`: a que a pessoa sempre usa ali, posta pelo app ao importar. */
  category_source: "rule" | "manual" | "auto" | null;
  origin: "manual" | "ofx" | "table" | "bank";
  import_id: string | null;
  transfer_id: string | null;
  tags: string[];
  /** Marcado pela pessoa como conferido com o banco. */
  reconciled: boolean;
  /** Quanto está ligado a um reembolso, sem sinal ("0.00" = nada). */
  reimbursed: string;
  /** Gasto dividido: a parte da pessoa, sem sinal; `null` = não dividido. */
  own_share: string | null;
  subcategory_id: string | null;
  /** Gasto fixo; `null` = vale o da subcategoria. */
  is_fixed: boolean | null;
  /** O que é de outra categoria, sem sinal; o resto fica na do lançamento. */
  parts: EntryPart[];
  installment: { number: number; total: number } | null;
  /** Cartão: primeiro dia do mês em que vence a fatura desta compra. */
  invoice: string | null;
};
export type EntryPart = { category_id: string; subcategory_id: string | null; amount: string };

export type TagTotal = {
  tag: string;
  currency: CurrencyCode;
  spent: string;
  received: string;
  count: number;
};

export const setTransactionMarks = (id: string, tags: string[], reconciled: boolean) =>
  request<void>(`/finance/transactions/${encodeURIComponent(id)}/marks`, {
    method: "PUT",
    body: JSON.stringify({ tags, reconciled }),
    headers: { "Content-Type": "application/json" },
  });
export const getTagTotals = (year: number) => request<TagTotal[]>(`/finance/tags?year=${year}`);

export type FinanceTransactionInput = {
  account_id: string;
  posted_on: string;
  amount: string;
  description: string;
  note?: string | null;
  category_id?: string | null;
};

// O lançamento por inteiro (ADR 0043): tudo num pedido só.
export type EntryPerson = { who: string; amount: string; remind_on: string; note: string | null };
export type Entry = {
  transaction: FinanceTransaction;
  links: { id: string; other: FinanceTransaction; amount: string }[];
  people: EntryPerson[];
  /** A regra que vale nele, mesmo quando a pessoa escolheu outra categoria. */
  rule: FinanceRule | null;
};
export type EntryInput = {
  /** Só o lançamento à mão muda isto. */
  base: Pick<FinanceTransactionInput, "account_id" | "posted_on" | "amount" | "description"> | null;
  title: string | null;
  category_id: string | null;
  subcategory_id: string | null;
  is_fixed: boolean | null;
  note: string | null;
  tags: string[];
  reconciled: boolean;
  parts: EntryPart[];
  /** `null`: deixa como está. */
  people: EntryPerson[] | null;
  links: { other_id: string; amount: string | null }[] | null;
};
export type EntryRepeat =
  | { kind: "installments"; count: number; number: number }
  | { kind: "every"; months: number; end: string | null };
export const getEntry = (entryId: string) => request<Entry>(`/finance/entries/${id(entryId)}`);
export const createEntry = (body: EntryInput & { repeat: EntryRepeat | null }) =>
  postJson<{ id: string }>("/finance/entries", body);
export const updateEntry = (entryId: string, body: EntryInput) =>
  jsonRequest<void>(`/finance/entries/${id(entryId)}`, "PUT", body);

/** O que muda em vários de uma vez; o que não vem fica como está. */
export type SeveralChanges = {
  category_id?: string;
  subcategory_id?: string;
  is_fixed?: boolean;
  reconciled?: boolean;
  add_tags?: string[];
};
/** Todos ou nenhum. */
export const updateEntries = (ids: string[], changes: SeveralChanges) =>
  jsonRequest<void>("/finance/entries/several", "PUT", { ids, ...changes });

export type Subcategory = {
  id: string;
  category_id: string;
  name: string;
  /** `null`: a da categoria. */
  nature: import("./finance").Nature | null;
  is_fixed: boolean;
};
export type SubcategoryInput = Pick<Subcategory, "name" | "nature" | "is_fixed">;
export const listSubcategories = () => request<Subcategory[]>("/finance/subcategories");
export const createSubcategory = (category_id: string, body: SubcategoryInput) =>
  postJson<{ id: string }>("/finance/subcategories", { ...body, category_id });
export const updateSubcategory = (subcategoryId: string, body: SubcategoryInput) =>
  jsonRequest<void>(`/finance/subcategories/${id(subcategoryId)}`, "PUT", body);
export const deleteSubcategory = (subcategoryId: string) =>
  jsonRequest<void>(`/finance/subcategories/${id(subcategoryId)}`, "DELETE");
export const setCategoryNature = (categoryId: string, nature: import("./finance").Nature | null) =>
  jsonRequest<void>(`/finance/categories/${id(categoryId)}/nature`, "PUT", { nature });

export type FinanceRule = {
  id: string;
  pattern: string;
  category_id: string;
  account_id: string | null;
  min_amount: string | null;
  max_amount: string | null;
  /** O que mais ela põe no lançamento, sem apagar o que a pessoa escreveu. */
  title: string | null;
  subcategory_id: string | null;
  tags: string[];
  reconciled: boolean;
};

/** Mês fechado em que pode faltar extrato, e os nomes das contas. */
export type IncompleteMonth = { month: string; accounts: string[] };

export type FinanceSummary = {
  /** Saldo de "Para terceiros (a receber)" em todo o histórico, em reais. */
  owed: string;
  /** Lançamentos do mês que ainda não dizem o que são (Lançamentos, "Para resolver"). */
  to_reconcile: number;
  /** Tudo o que falta receber de alguém em reais (aba A receber), fora `owed`. */
  receivable: string;
  month: string;
  accounts: FinanceAccount[];
  totals: import("./finance").CategoryTotal[];
  transfer_suggestions: number;
  /** Receitas e gastos dos 6 meses até `month`, por moeda (mês sem movimento zerado). */
  trend: import("./finance").FinanceMonthFlow[];
  /** Os 12 meses fechados antes de `month`: a base única do gasto médio. */
  closed: import("./finance").FinanceMonthFlow[];
  /** O que entrou nos cartões sem categoria no mês, fora das somas: estorno ou pagamento da
   * fatura sem ligação (a pessoa diz qual). */
  card_credits: { currency: CurrencyCode; total: string; count: number }[];
  /** Meses fechados (até `month`) em que pode faltar extrato: continuam nas médias, marcados. */
  incomplete: IncompleteMonth[];
};

export type FinancePreview = {
  rows: {
    posted_on: string;
    amount: string;
    description: string;
    category_id: string | null;
    duplicate: boolean;
    /** Lote: parece transferência entre contas da pessoa. */
    transfer?: boolean;
    /** Parece o lançamento que um recorrente já criou (a importação a deixa de fora, se pedido). */
    recurring?: { description: string; posted_on: string; amount: string } | null;
    /** A categoria é a que a pessoa sempre usa ali. */
    automatic?: boolean;
    /** A que a planilha traz e a pessoa ainda não tem. */
    category_name?: string;
  }[];
  errors: { line: number; message: string }[];
  already_imported: boolean;
  other_account_id: string | null;
  account_mismatch: boolean;
  currency_mismatch: boolean;
  bank_balance: string | null;
  bank_balance_date: string | null;
  /** Fatura de cartão numa conta, ou extrato de conta num cartão. */
  kind_mismatch: boolean;
  origin: "ofx" | "table";
  /** Planilha: as colunas usadas; sem elas, o cabeçalho e algumas linhas para escolher. */
  mapping: TableMapping | null;
  needs_mapping: boolean;
  headers: string[];
  sample: string[][];
  /** Planilha: as categorias e subcategorias ("Casa / Luz") que a pessoa ainda não tem. */
  new_categories?: string[];
};

export type FinanceImportResult = {
  import_id: string | null;
  read: number;
  inserted: number;
  duplicates: number;
  categorized: number;
  already_imported: boolean;
  errors: { line: number; message: string }[];
  /** Linhas que já estavam no app (de um recorrente, digitadas ou de outro arquivo). */
  recurring_skipped: number;
  /** Com a categoria que a pessoa sempre usa ali. */
  automatic?: number;
  /** Já estavam no app e ganharam a categoria ou o nome que a planilha trazia. */
  completed?: number;
};

export type FinanceImport = {
  id: string;
  account_id: string;
  file_name: string;
  rows_read: number;
  rows_inserted: number;
  created_at: string;
};

function jsonRequest<T>(path: string, method: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
  });
}

const id = encodeURIComponent;

export const listFinanceAccounts = () => request<FinanceAccount[]>("/finance/accounts");
export const createFinanceAccount = (input: FinanceAccountInput) =>
  postJson<{ id: string }>("/finance/accounts", input);
export const updateFinanceAccount = (accountId: string, input: FinanceAccountInput) =>
  jsonRequest<void>(`/finance/accounts/${id(accountId)}`, "PUT", input);
export const deleteFinanceAccount = (accountId: string, confirmation?: string) =>
  jsonRequest<void>(
    `/finance/accounts/${id(accountId)}`,
    "DELETE",
    confirmation ? { confirmation } : undefined,
  );

export const listFinanceCategories = () =>
  request<import("./finance").FinanceCategory[]>("/finance/categories");
export const createFinanceCategory = (kind: "expense" | "income", name: string) =>
  postJson<{ id: string }>("/finance/categories", { kind, name });
export const renameFinanceCategory = (categoryId: string, name: string) =>
  jsonRequest<void>(`/finance/categories/${id(categoryId)}`, "PATCH", { name });
export const setFinanceCategoryNeutral = (categoryId: string, neutral: boolean) =>
  jsonRequest<void>(`/finance/categories/${id(categoryId)}/neutral`, "PUT", { neutral });
export const deleteFinanceCategory = (categoryId: string) =>
  jsonRequest<void>(`/finance/categories/${id(categoryId)}`, "DELETE");

export function listFinanceTransactions(filters: {
  month: string;
  account_id?: string;
  category_id?: string;
  uncategorized?: boolean;
  /** O ano inteiro do mês pedido. */
  whole_year?: boolean;
}): Promise<FinanceTransaction[]> {
  const query = new URLSearchParams();
  query.set("month", filters.month);
  if (filters.account_id) query.set("account_id", filters.account_id);
  if (filters.category_id) query.set("category_id", filters.category_id);
  if (filters.uncategorized) query.set("uncategorized", "true");
  if (filters.whole_year) query.set("whole_year", "true");
  return request<FinanceTransaction[]>(`/finance/transactions?${query.toString()}`);
}
export const updateFinanceTransaction = (transactionId: string, input: FinanceTransactionInput) =>
  jsonRequest<void>(`/finance/transactions/${id(transactionId)}`, "PUT", input);
export const categorizeFinanceTransaction = (
  transactionId: string,
  body: { category_id: string | null; note?: string | null; change_note?: boolean },
) => jsonRequest<void>(`/finance/transactions/${id(transactionId)}`, "PATCH", body);
/** "Aplicar a parecidos": a categoria no lançamento e a regra para os outros. */
/** `details`: a regra leva também o nome e as etiquetas do lançamento. */
export const createRuleFrom = (transactionId: string, categoryId: string, details = false) =>
  postJson<{ rule_id: string; recategorized: number }>("/finance/rules", {
    transaction_id: transactionId,
    category_id: categoryId,
    details,
  });
export const deleteFinanceTransaction = (transactionId: string) =>
  jsonRequest<void>(`/finance/transactions/${id(transactionId)}`, "DELETE");

export const listFinanceRules = () => request<FinanceRule[]>("/finance/rules");
export const deleteFinanceRule = (ruleId: string) =>
  jsonRequest<{ recategorized: number }>(`/finance/rules/${id(ruleId)}`, "DELETE");

/** Regra feita na tela de regras (F3c): conta e faixa de valor (absoluto) opcionais. */
export type FinanceRuleInput = Omit<
  FinanceRule,
  "id" | "title" | "subcategory_id" | "tags" | "reconciled"
> &
  Partial<Pick<FinanceRule, "title" | "subcategory_id" | "tags" | "reconciled">>;

/** O que a regra faria antes de gravar: onde casa, o que muda e o que fica (à mão). */
export type FinanceRulePreview = {
  matched: number;
  changed: number;
  kept_manual: number;
  examples: {
    posted_on: string;
    description: string;
    amount: string;
    currency: CurrencyCode;
    category_id: string | null;
  }[];
};

export const createFinanceRule = (input: FinanceRuleInput) =>
  postJson<{ rule_id: string | null; recategorized: number }>("/finance/rules/manual", input);
export const updateFinanceRule = (ruleId: string, input: FinanceRuleInput) =>
  jsonRequest<{ recategorized: number }>(`/finance/rules/${id(ruleId)}`, "PUT", input);
/** POST com corpo: o texto e a faixa da regra não vão para a URL (nem para os logs). */
export const previewFinanceRule = (input: FinanceRuleInput, ruleId: string | null) =>
  postJson<FinanceRulePreview>("/finance/rules/preview", { ...input, rule_id: ruleId });

export type RuleTableLine = {
  line: number;
  pattern: string;
  category: string;
  subcategory: string;
  title: string;
  tag: string;
  status: "new" | "new_category" | "exists" | "repeated" | "invalid";
  message: string;
};
export type RuleTablePreview = {
  lines: RuleTableLine[];
  new_categories: string[];
  /** Quantos lançamentos mudariam de categoria. */
  changed: number;
};
/** A tabela de palavras-chave colada da planilha: uma regra por linha. */
export const previewRuleTable = (text: string) =>
  postJson<RuleTablePreview>("/finance/rules/table/preview", { text });
export const createRuleTable = (text: string, createCategories: boolean) =>
  postJson<{ created: number; recategorized: number }>("/finance/rules/table", {
    text,
    create_categories: createCategories,
  });

/** Onde a pessoa vem escolhendo outra categoria que não a da regra. */
export type RuleDifference = { rule: FinanceRule; category_id: string; times: number };
export const listRuleDifferences = () => request<RuleDifference[]>("/finance/rules/differences");

export const listTransferSuggestions = () =>
  request<{ outgoing: FinanceTransaction; incoming: FinanceTransaction }[]>(
    "/finance/transfers/suggestions",
  );
export const linkTransfer = (outgoing: string, incoming: string) =>
  postJson<{ id: string }>("/finance/transfers", { outgoing, incoming });
export const unlinkTransfer = (group: string) =>
  jsonRequest<void>(`/finance/transfers/${id(group)}`, "DELETE");

function statementForm(
  accountId: string,
  file: File,
  mapping?: TableMapping | null,
  leaveOut?: boolean,
): FormData {
  const body = new FormData();
  body.append("account_id", accountId);
  body.append("file", file);
  if (mapping) body.append("mapping", JSON.stringify(mapping));
  if (leaveOut !== undefined) body.append("skip_recurring", String(leaveOut));
  return body;
}
export const previewStatement = (accountId: string, file: File, mapping?: TableMapping | null) =>
  request<FinancePreview>("/finance/imports/preview", {
    method: "POST",
    body: statementForm(accountId, file, mapping),
  });
/** `leaveOut`: a linha que um recorrente já lançou fica de fora (padrão); `false` importa tudo. */
export const importStatement = (
  accountId: string,
  file: File,
  mapping?: TableMapping | null,
  leaveOut = true,
  createCategories = false,
) => {
  const body = statementForm(accountId, file, mapping, leaveOut);
  // As categorias que a planilha traz e a pessoa não tem.
  if (createCategories) body.append("create_categories", "true");
  return request<FinanceImportResult>("/finance/imports", { method: "POST", body });
};
/** Um arquivo na prévia do lote: a conta (descoberta pelo número ou a padrão) e o resultado. */
export type BatchPreviewItem = {
  account_id: string;
  detected: boolean;
  needs_mapping: boolean;
  error: string | null;
  preview: FinancePreview | null;
};

export type BatchImportedItem = {
  account_id: string;
  error: string | null;
  result: FinanceImportResult | null;
};

/** `accounts`: conta escolhida de cada arquivo, na ordem ("" = descobrir). */
function batchForm(
  accountId: string,
  files: File[],
  accounts: string[],
  leaveOut?: boolean,
): FormData {
  const body = new FormData();
  body.append("account_id", accountId);
  body.append("accounts", accounts.join(","));
  if (leaveOut !== undefined) body.append("skip_recurring", String(leaveOut));
  for (const file of files) body.append("files", file);
  return body;
}
export const previewBatch = (accountId: string, files: File[], accounts: string[]) =>
  request<BatchPreviewItem[]>("/finance/imports/batch/preview", {
    method: "POST",
    body: batchForm(accountId, files, accounts),
  });
export const importBatch = (
  accountId: string,
  files: File[],
  accounts: string[],
  leaveOut = true,
) =>
  request<BatchImportedItem[]>("/finance/imports/batch", {
    method: "POST",
    body: batchForm(accountId, files, accounts, leaveOut),
  });

export const listFinanceImports = () => request<FinanceImport[]>("/finance/imports");
export const undoFinanceImport = (importId: string) =>
  jsonRequest<void>(`/finance/imports/${id(importId)}`, "DELETE");

export const getFinanceSummary = (month: string) =>
  request<FinanceSummary>(`/finance/summary?month=${encodeURIComponent(month)}`);

// --- Open Finance (ADR 0046) -------------------------------------------------------

/** `renew`: a autorização venceu ou as chaves foram recusadas. */
export type BankStatus = "ok" | "renew" | "failed";
export type BankLink = {
  id: string;
  account_id: string;
  bank: string;
  since: string;
  status: BankStatus;
  /** Última leitura que deu certo. */
  synced_at: string;
  due: boolean;
};
export type BankOverview = { connected: boolean; links: BankLink[] };
export type BankOffer = {
  external_id: string;
  kind: string;
  bank: string;
  currency: string;
  balance: string | null;
  linked_to: string | null;
};
export type BankSynced = {
  account_id: string;
  bank: string;
  status: BankStatus;
  inserted: number;
  already: number;
  unread: number;
};

export const getBanks = () => request<BankOverview>("/finance/bank");
export const saveBankAccess = (client_id: string, client_secret: string) =>
  jsonRequest<void>("/finance/bank/access", "PUT", { client_id, client_secret, consent: true });
export const forgetBankAccess = () => jsonRequest<void>("/finance/bank/access", "DELETE");
export const getBankOffers = (item_id: string) =>
  jsonRequest<BankOffer[]>("/finance/bank/accounts", "POST", { item_id });
export const linkBank = (
  item_id: string,
  since: string,
  accounts: { external_id: string; account_id: string | null }[],
) => jsonRequest<BankSynced[]>("/finance/bank/links", "POST", { item_id, since, accounts });
/** O que ligar traria: nada foi gravado. */
export type BankPreview = {
  external_id: string;
  name: string;
  new_account: boolean;
  inserted: number;
  already: number;
  unread: number;
  currency: CurrencyCode;
  /** Saldo do app depois de ligar. */
  balance: string;
  /** Saldo do banco; nulo no cartão. */
  bank_balance: string | null;
  /** Os mais novos, até 100. */
  lines: { posted_on: string; description: string; amount: string }[];
};
export const previewBank = (
  item_id: string,
  since: string,
  accounts: { external_id: string; account_id: string | null }[],
) => jsonRequest<BankPreview[]>("/finance/bank/preview", "POST", { item_id, since, accounts });
export const syncBanks = (only_due: boolean) =>
  jsonRequest<BankSynced[]>("/finance/bank/sync", "POST", { only_due });
export const unlinkBank = (linkId: string) =>
  jsonRequest<void>(`/finance/bank/links/${id(linkId)}`, "DELETE");

// --- Histórico e calendário (Finanças) ---------------------------------------------

/** Gasto por categoria nos 12 meses até o escolhido, em reais (`category_id` null = sem). */
export type SpendingHistory = {
  months: string[];
  rows: { category_id: string | null; values: string[]; total: string; average: string }[];
};

export const getSpendingHistory = (month: string) =>
  request<SpendingHistory>(`/finance/spending-history?month=${encodeURIComponent(month)}`);

/** Receitas e gastos de cada dia do mês com movimento, em reais. */
export type DayFlow = { day: string; income: string; expense: string };

export const getMonthDays = (month: string) =>
  request<DayFlow[]>(`/finance/days?month=${encodeURIComponent(month)}`);

/** Médias por mês dos últimos meses fechados contra os mesmos meses do ano anterior. */
export type LifestyleTrend = {
  months: number;
  first: string;
  last: string;
  income_before: string;
  income_now: string;
  expense_before: string;
  expense_now: string;
  verdict: "absorbed" | "saved" | "spending_up" | "income_down" | "spending_down" | "steady";
};

export type CategoryChange = {
  kind: "expense" | "income";
  category_id: string | null;
  now: string;
  before: string;
};

export type PeriodComparison = {
  start: string;
  end: string;
  before_start: string;
  before_end: string;
  /** Da maior diferença para a menor. */
  rows: CategoryChange[];
};

/** Gasto médio por dia da semana (de segunda a domingo) e por dia do mês (1 a 31). */
export type Rhythm = { months: number; weekdays: string[]; days: string[] };

export type FinanceTrends = {
  lifestyle: LifestyleTrend | null;
  month: PeriodComparison;
  year: PeriodComparison;
  rhythm: Rhythm | null;
};

export const getFinanceTrends = (month: string) =>
  request<FinanceTrends>(`/finance/trends?month=${encodeURIComponent(month)}`);

// --- Orçamento (Finanças F3) ------------------------------------------------------

export type BudgetStatus = "ok" | "warn" | "over" | "none";

/** Uma categoria no mês: orçado (null = sem orçamento), gasto, quanto falta e situação. */
export type BudgetLine = {
  category_id: string;
  budget: string | null;
  spent: string;
  remaining: string | null;
  pct_used: string | null;
  status: BudgetStatus;
  /** O valor do mês é a exceção (não o padrão de todo mês). */
  month_only: boolean;
  /** A sobra dos meses anteriores, já contada em `remaining`, `pct_used` e `status`. */
  carried: string;
  /** A sobra passa para o mês seguinte. */
  carries: boolean;
};

export type MonthBudget = {
  month: string;
  lines: BudgetLine[];
  total_budget: string;
  total_spent: string;
};

/** Evento disparado quando Finanças muda (orçamento, lançamentos): o selo do menu relê. */
export const FINANCE_CHANGED_EVENT = "carteira:finance-changed";

export function financeChanged(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(FINANCE_CHANGED_EVENT));
}

export const getMonthBudget = (month: string) =>
  request<MonthBudget>(`/finance/budgets?month=${encodeURIComponent(month)}`);

/** `month` (AAAA-MM) grava só aquele mês; `null`, o padrão de todo mês. */
/** `carry`: a sobra passa para o mês seguinte (só no padrão; sem dizer, fica como estava). */
export const setBudget = (
  categoryId: string,
  amount: string,
  month: string | null,
  carry?: boolean,
) =>
  request<void>(`/finance/budgets/${encodeURIComponent(categoryId)}`, {
    method: "PUT",
    body: JSON.stringify({ amount, month, carry }),
    headers: { "Content-Type": "application/json" },
  });

/** Passa parte do orçamento de uma categoria para outra, só no mês. */
export const moveBudget = (month: string, from: string, to: string, amount: string) =>
  postJson<void>("/finance/budgets/move", {
    month,
    from_category_id: from,
    to_category_id: to,
    amount,
  });

/** Para que serve cada gasto do mês e o acumulado contra o normal, em reais. */
export type FinanceInsights = {
  natures: { nature: import("./finance").Nature | null; total: string }[];
  subcategories: { category_id: string; subcategory_id: string; total: string }[];
  pace: {
    /** Quantos meses fechados formam o normal (0 = ainda não há). */
    months: number;
    /** `spent` nulo depois de hoje. */
    days: { day: string; spent: string | null; normal: string | null }[];
  };
};
export const getFinanceInsights = (month: string) =>
  request<FinanceInsights>(`/finance/insights?month=${encodeURIComponent(month)}`);

/** O que já está comprometido em cada fatura a partir do mês. */
export type UpcomingInvoice = {
  month: string;
  due: string;
  purchases: string;
  installments: string;
  total: string;
};
export const getUpcomingInvoices = (cardId: string, month: string) =>
  request<UpcomingInvoice[]>(
    `/finance/cards/${encodeURIComponent(cardId)}/upcoming?month=${encodeURIComponent(month)}`,
  );

export const deleteBudget = (categoryId: string, month: string | null) =>
  request<void>(
    `/finance/budgets/${encodeURIComponent(categoryId)}${month ? `?month=${encodeURIComponent(month)}` : ""}`,
    { method: "DELETE" },
  );

// --- Grupos do orçamento por % da receita (estilo AUVP) --------------------------

/** Um grupo no mês: a meta é a % da receita do mês (null = sem receita ainda). */
export type BudgetGroupLine = {
  id: string;
  name: string;
  percent: string;
  category_ids: string[];
  target: string | null;
  spent: string;
  remaining: string | null;
  pct_used: string | null;
  status: BudgetStatus;
};

export type MonthBudgetGroups = {
  month: string;
  income: string;
  /** Soma das % dos grupos (pode passar de 100). */
  allocated: string;
  /** Gasto das categorias fora de qualquer grupo. */
  ungrouped: string;
  groups: BudgetGroupLine[];
};

export type BudgetGroupInput = { name: string; percent: string; category_ids: string[] };

export const getBudgetGroups = (month: string) =>
  request<MonthBudgetGroups>(`/finance/budget-groups?month=${encodeURIComponent(month)}`);

export const createBudgetGroup = (input: BudgetGroupInput) =>
  request<{ id: string }>("/finance/budget-groups", {
    method: "POST",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const updateBudgetGroup = (id: string, input: BudgetGroupInput) =>
  request<void>(`/finance/budget-groups/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const deleteBudgetGroup = (id: string) =>
  request<void>(`/finance/budget-groups/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Previsão (Finanças F3b) ------------------------------------------------------

/** Gasto previsto: a cada `every_months` meses desde `start` (null = só uma vez), até `end`. */
export type Forecast = {
  id: string;
  name: string;
  category_id: string;
  amount: string;
  start: string;
  every_months: number | null;
  end: string | null;
  /** O próximo mês (a partir deste) em que acontece; null se já acabou. */
  next: string | null;
};

export type ForecastInput = Omit<Forecast, "id" | "next">;

export type ProjectionMonth = {
  month: string;
  forecast: string;
  installments: string;
  /** Gastos recorrentes do mês (em reais, contas ativas, sem os pulados). */
  recurring: string;
  budget: string;
  /**
   * O previsto, recorrentes e parcelas só das categorias com orçamento no mês: é o que se
   * compara com `budget` (o orçamento não cobre as outras categorias).
   */
  budgeted: string;
  categories: {
    category_id: string | null;
    forecast: string;
    installments: string;
    recurring: string;
  }[];
};

/** Previsão do mês escolhido; `realized` é o gasto que a realizou (null = em aberto). */
export type ForecastOccurrence = {
  forecast_id: string;
  name: string;
  category_id: string;
  amount: string;
  realized: string | null;
  /** O recorrente do mês que cobre a previsão (ela não conta naquele mês); null = nenhum. */
  covered_by: string | null;
};

/** Saldo projetado: o de hoje + receita média − o maior entre o gasto médio e o previsto. */
export type BalanceProjection = {
  start: string;
  income: string;
  expense: string;
  months_used: number;
  /** Meses da média em que pode faltar extrato. */
  incomplete: IncompleteMonth[];
  /** O que ainda falta entrar e sair no mês em curso: o resto já está em `start`. */
  income_left: string;
  expense_left: string;
  /** No fim de cada um dos 12 meses, na ordem de `months`. */
  balances: string[];
};

export type ForecastProjection = {
  month: string;
  months: ProjectionMonth[];
  occurrences: ForecastOccurrence[];
  /** Só quando a projeção começa no mês de hoje e houve movimento nos últimos 12 meses. */
  balance: BalanceProjection | null;
};

export const listForecasts = () => request<Forecast[]>("/finance/forecasts");

export const createForecast = (body: ForecastInput) =>
  request<Forecast>("/finance/forecasts", {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });

export const updateForecast = (id: string, body: ForecastInput) =>
  request<Forecast>(`/finance/forecasts/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });

export const deleteForecast = (id: string) =>
  request<void>(`/finance/forecasts/${encodeURIComponent(id)}`, { method: "DELETE" });

export const getForecastProjection = (month: string) =>
  request<ForecastProjection>(`/finance/forecast?month=${encodeURIComponent(month)}`);

/** Cofrinho de um gasto previsto que não é mensal, para a próxima vez (`due`). */
export type PiggyBank = {
  forecast_id: string;
  name: string;
  category_id: string;
  amount: string;
  due: string;
  /** Meses que ainda dá para guardar, contando este (no mínimo 1). */
  months_left: number;
  saved: string;
  missing: string;
  per_month: string;
};

export type PiggyBanks = { items: PiggyBank[]; per_month: string; saved: string };

export const getPiggyBanks = () => request<PiggyBanks>("/finance/piggy-banks");

/** Grava o total guardado (não o acréscimo) para o gasto do mês `due`. */
export const savePiggyBank = (forecastId: string, saved: string, due: string) =>
  request<void>(`/finance/piggy-banks/${encodeURIComponent(forecastId)}`, {
    method: "PUT",
    body: JSON.stringify({ saved, due }),
    headers: { "Content-Type": "application/json" },
  });

/** Gasto dos últimos 12 meses fechados contra os 12 anteriores, com o IPCA na mesma conta. */
export type PersonalInflation = {
  first: string;
  last: string;
  before: string;
  now: string;
  pct: string;
  /** Nulo sem o dado do Banco Central. */
  ipca_pct: string | null;
  /** `pct` nulo = sem gasto no ano anterior. */
  categories: { category_id: string | null; before: string; now: string; pct: string | null }[];
};

/** Nulo sem gasto em cada um dos 24 meses. */
export const getPersonalInflation = () =>
  request<PersonalInflation | null>("/finance/personal-inflation");

/** Um gasto do mês muito acima do comum (`usual`) da categoria. */
export type UnusualSpending = {
  id: string;
  posted_on: string;
  description: string;
  category_id: string;
  amount: string;
  usual: string;
  tags: string[];
};

export const listUnusualSpending = (month: string) =>
  request<UnusualSpending[]>(`/finance/unusual?month=${encodeURIComponent(month)}`);

// --- Dívidas e financiamentos (ADR 0034) ---------------------------------------------

export type Loan = {
  id: string;
  name: string;
  /** `price`: parcela sempre igual; `sac`: a parcela cai todo mês. */
  method: "price" | "sac";
  amount: string;
  rate_pct: string;
  rate_period: "month" | "year";
  months: number;
  first_due: string;
  /** O saldo que o banco mostra, se a pessoa informou, e o dia dele. */
  balance_informed: string | null;
  balance_on: string | null;
  /** Situação de hoje: as parcelas vencidas contam como pagas. */
  paid: number;
  balance: string;
  interest_paid: string;
  interest_left: string;
  /** Nulos quando a dívida terminou. */
  next_payment: string | null;
  next_due: string | null;
  last_due: string;
  yearly_pct: string;
};

export type LoanInput = Pick<
  Loan,
  "name" | "method" | "amount" | "rate_pct" | "rate_period" | "months" | "first_due" | "balance_on"
> & { balance: string | null };

export type Installment = {
  number: number;
  due: string;
  payment: string;
  interest: string;
  principal: string;
  balance: string;
};

/** Zero meses = quitou. */
export type LoanOutcome = {
  months: number;
  payment: string;
  interest: string;
  interest_saved: string;
};

/** `shorter` mantém a parcela e acaba antes; `lighter` mantém o prazo com parcela menor. */
export type LoanSimulation = { shorter: LoanOutcome; lighter: LoanOutcome };

const loanUrl = (id: string) => `/finance/loans/${encodeURIComponent(id)}`;

export const listLoans = () => request<Loan[]>("/finance/loans");
export const createLoan = (body: LoanInput) => postJson<Loan>("/finance/loans", body);
export const updateLoan = (id: string, body: LoanInput) =>
  request<Loan>(loanUrl(id), {
    method: "PUT",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
export const deleteLoan = (id: string) => request<void>(loanUrl(id), { method: "DELETE" });
export const listInstallments = (id: string) =>
  request<Installment[]>(`${loanUrl(id)}/installments`);
/** Só calcula: nada é gravado. */
export const simulateLoan = (id: string, extra: string) =>
  postJson<LoanSimulation>(`${loanUrl(id)}/simulate`, { extra });

// --- Cashback, pontos e milhas (Finanças) --------------------------------------------

export type Reward = {
  id: string;
  name: string;
  kind: "points" | "miles" | "cashback";
  /** Pontos e milhas inteiros ("12000.00"); cashback em reais. */
  balance: string;
  expiring: string | null;
  expires_on: string | null;
  result_year: number | null;
  returned: string | null;
  fee: string | null;
};
export type RewardInput = Omit<Reward, "id">;

const rewardUrl = (id: string) => `/finance/rewards/${encodeURIComponent(id)}`;

export const listRewards = () => request<Reward[]>("/finance/rewards");
export const createReward = (body: RewardInput) => postJson<Reward>("/finance/rewards", body);
export const updateReward = (id: string, body: RewardInput) =>
  jsonRequest<Reward>(rewardUrl(id), "PUT", body);
export const deleteReward = (id: string) => request<void>(rewardUrl(id), { method: "DELETE" });

// --- Lançamentos recorrentes (Finanças) ----------------------------------------------

/** O modelo que se repete; `amount` com sinal (saída negativa). Nada se lança sozinho. */
export type Recurring = {
  id: string;
  description: string;
  account_id: string;
  category_id: string | null;
  amount: string;
  /** Dia do mês (1 a 31); em mês mais curto vale o último dia. */
  day: number;
  every_months: number;
  start: string;
  end: string | null;
};

export type RecurringInput = Omit<Recurring, "id">;

/** `arrived`: já está nos lançamentos (veio do extrato, por exemplo). */
export type OccurrenceState = "open" | "posted" | "skipped" | "arrived";

export type RecurringOccurrence = {
  recurring_id: string;
  description: string;
  account_id: string;
  category_id: string | null;
  amount: string;
  date: string;
  state: OccurrenceState;
  /** O lançamento criado (`posted`) ou o que já a realizou (`arrived`). */
  transaction_id: string | null;
  /**
   * Em aberto ou que já veio: a média dos últimos lançamentos que o modelo criou (com o sinal
   * dele), para "outro valor". `null` sem histórico ou com a média igual ao valor do modelo.
   */
  suggested_amount: string | null;
  /** Quantos lançamentos entraram na média (0 sem sugestão). */
  suggested_count: number;
};

export const listRecurring = () => request<Recurring[]>("/finance/recurring");

export const createRecurring = (body: RecurringInput) =>
  postJson<Recurring>("/finance/recurring", body);

export const updateRecurring = (recurringId: string, body: RecurringInput) =>
  jsonRequest<Recurring>(`/finance/recurring/${id(recurringId)}`, "PUT", body);

export const deleteRecurring = (recurringId: string) =>
  jsonRequest<void>(`/finance/recurring/${id(recurringId)}`, "DELETE");

export const getRecurringDue = (month: string) =>
  request<RecurringOccurrence[]>(`/finance/recurring/due?month=${encodeURIComponent(month)}`);

/** Cria o lançamento do mês no dia previsto; `amount` (mesmo sentido) para a conta variável. */
export const postRecurring = (recurringId: string, month: string, amount?: string) =>
  postJson<{ transaction_id: string }>(
    `/finance/recurring/${id(recurringId)}/post`,
    amount === undefined ? { month } : { month, amount },
  );

export const skipRecurring = (recurringId: string, month: string) =>
  jsonRequest<void>(`/finance/recurring/${id(recurringId)}/skip`, "POST", { month });

export const reopenRecurring = (recurringId: string, month: string) =>
  jsonRequest<void>(
    `/finance/recurring/${id(recurringId)}/skip?month=${encodeURIComponent(month)}`,
    "DELETE",
  );

// --- Sugestões pelo histórico (Finanças) ---------------------------------------------

/** Gasto que volta a intervalos iguais: vira previsão se a pessoa aceitar. */
export type RecurringSuggestion = {
  pattern: string;
  category_id: string | null;
  amount: string;
  every_months: number;
  last: string;
  next: string;
  count: number;
  /** O dia do mês em que costuma cair (para virar recorrente). */
  day: number;
  /** A conta da cobrança mais recente; `null` quando está arquivada (sem como lançar). */
  account_id: string | null;
};

/** Texto repetido que nenhuma regra pega (categoria quando as escolhas à mão concordam). */
export type RuleSuggestion = { pattern: string; category_id: string | null; count: number };

/** Cobrança de preço estável cuja última veio pelo menos 5% acima da média das anteriores. */
export type PriceRise = {
  pattern: string;
  category_id: string | null;
  usual: string;
  amount: string;
  every_months: number;
  /** AAAA-MM da última cobrança. */
  month: string;
};

/** O que costuma vir uma vez e veio repetido no mês, com o mesmo valor. */
export type RepeatedCharge = {
  pattern: string;
  category_id: string | null;
  amount: string;
  count: number;
  month: string;
  days: number[];
  /** Quantas foram estornadas: `days` ainda as inclui, `count` não. */
  refunded: number;
};

/** Tarifas bancárias e IOF do ano, com os estornos abatidos. */
export type YearFees = {
  year: number;
  fees: string;
  iof: string;
  /** Juros, multa e encargos de atraso pagos. */
  interest: string;
  count: number;
  /** O que mais pesou, do maior para o menor. */
  top: { name: string; amount: string }[];
};

export type FinanceSuggestions = {
  recurring: RecurringSuggestion[];
  rules: RuleSuggestion[];
  price_rises: PriceRise[];
  repeated: RepeatedCharge[];
  fees: YearFees;
};

export const getFinanceSuggestions = () => request<FinanceSuggestions>("/finance/suggestions");

// --- Cartões (Finanças F2) ---------------------------------------------------------

export type CardInvoice = {
  card_id: string;
  /** AAAA-MM do vencimento. */
  month: string;
  closing: string;
  due: string;
  previous_closing: string;
  currency: CurrencyCode;
  /** O que se deve: compras menos estornos. */
  total: string;
  paid: string;
  status: "open" | "closed" | "paid" | "overdue";
  entries: FinanceTransaction[];
  /** Pagamentos do extrato ainda não ligados ao cartão (confirmar no Resumo). */
  pending_transfers: number;
  /** Limite comprometido hoje (dívida + parcelas que vêm); null sem limite cadastrado. */
  limit: {
    limit: string;
    used: string;
    available: string;
    pct_used: string;
    status: "ok" | "warn" | "over";
  } | null;
  /** Parcelas que ainda vêm (não somam no total). */
  projected: {
    posted_on: string;
    amount: string;
    description: string;
    number: number;
    total: number;
  }[];
};

export const getCardInvoice = (cardId: string, month: string) =>
  request<CardInvoice>(
    `/finance/cards/${encodeURIComponent(cardId)}/invoice?month=${encodeURIComponent(month)}`,
  );
export const payCardInvoice = (
  cardId: string,
  input: { from_account_id: string; amount: string; posted_on: string },
) => postJson<{ id: string }>(`/finance/cards/${encodeURIComponent(cardId)}/payments`, input);

/** PTAX de venda mais recente (reais por dólar); nulos sem dado ou com a busca desligada. */
export const getPtax = () => request<{ rate: string | null; date: string | null }>("/market/ptax");

/** CDI recente anualizado e IPCA de 12 meses (Banco Central): partida do simulador. */
export const getMarketPremises = () => request<CurvePremises>("/market/premises");

/** Uma opção do comparador de renda fixa (caso rf-002). */
export type FixedIncomeOutcome = {
  gross: string;
  iof: string;
  income_tax: string;
  net: string;
  /** Líquida, ao ano; nula sem dia útil no prazo. */
  net_annual_pct: string | null;
  /** % do CDI de um CDB que deixaria o mesmo líquido; nulo sem o CDI. */
  cdb_cdi_pct: string | null;
};
export type FixedIncomeComparison = {
  today: string;
  premises: CurvePremises | null;
  /** Na ordem das opções pedidas; nulo sem o índice da opção. */
  results: (FixedIncomeOutcome | null)[];
};
/** Só calcula: nada é gravado e o valor vai no corpo, nunca na URL. */
export const compareFixedIncome = (input: CompareInput) =>
  postJson<FixedIncomeComparison>("/market/fixed-income/compare", input);

// Visão da família (ADR 0018): acesso só de leitura entre contas.
export type Given = {
  id: string;
  portfolio_id: string;
  portfolio_name: string;
  email: string;
  allow_quotes: boolean;
  /** Vê também os totais do mês em Finanças. */
  allow_finance: boolean;
  allow_report: boolean;
  created_at: string;
  last_viewed_at: string | null;
};
export type Received = {
  id: string;
  portfolio_name: string;
  owner_email: string;
  /** O dono deixou ver com cotações. */
  allow_quotes: boolean;
  /** O dono deixou ver os totais do mês em Finanças. */
  allow_finance: boolean;
  /** O dono deixou ver o relatório do mês. */
  allow_report: boolean;
  created_at: string;
};
export type SharedView = {
  portfolio_name: string;
  owner_email: string;
  quotes_allowed: boolean;
  /** Só os campos que a visão mostra: vendas, instituição e metas não saem. */
  portfolio: {
    quotes_requested: boolean;
    summary: Pick<
      CurrencySummary,
      | "currency"
      | "total_cost"
      | "market_value"
      | "unrealized_profit"
      | "current_value"
      | "holdings_value"
      | "net_worth"
      | "income_received"
    >[];
    positions: Pick<
      Position,
      | "ticker"
      | "name"
      | "asset_class"
      | "currency"
      | "quantity"
      | "average_cost"
      | "total_cost"
      | "market_price"
      | "market_value"
      | "weight_pct"
      | "income_received"
      | "quote_as_of"
    >[];
    holdings: Pick<
      Holding,
      | "id"
      | "name"
      | "asset_class"
      | "currency"
      | "is_emergency_reserve"
      | "current_value"
      | "as_of"
      | "closed"
    >[];
  };
  income: {
    summary: Pick<
      IncomeSummary,
      | "currency"
      | "total"
      | "last_12_months"
      | "monthly_average"
      | "average_months"
      | "estimated_12_months"
    >[];
    months: IncomeOverview["months"];
    events: Pick<
      IncomeEventItem,
      "id" | "pay_date" | "ticker" | "kind" | "amount" | "currency" | "source"
    >[];
  };
};

export const getShares = () => request<{ given: Given[]; received: Received[] }>("/shares");
/** Dar acesso pede a senha de novo e, com o 2FA ligado, um código. */
export const createShare = (body: {
  portfolio_id: string;
  email: string;
  allow_quotes: boolean;
  allow_finance: boolean;
  allow_report: boolean;
  password: string;
  code?: string;
}) => postJson<{ id: string }>("/shares", body);
/** O dono tira o acesso, ou quem vê sai. */
export const removeShare = (id: string) =>
  request<void>(`/shares/${encodeURIComponent(id)}`, { method: "DELETE" });
/** Cada pedido fica registrado na conta do dono. */
export const getSharedView = (id: string, quotes: boolean) =>
  request<SharedView>(`/shared/${encodeURIComponent(id)}${quotes ? "?quotes=true" : ""}`);

/** Finanças de outra pessoa (ADR 0026): só somas, sem lançamentos nem nomes de contas. */
export type SharedFinance = {
  month: string;
  /** `cards` negativo = a pagar. */
  balances: { currency: CurrencyCode; cash: string; cards: string }[];
  /** O mês, uma linha por moeda. */
  flows: import("./finance").FinanceMonthFlow[];
  /** `name` nulo = sem categoria. */
  categories: {
    name: string | null;
    kind: "expense" | "income";
    currency: CurrencyCode;
    total: string;
  }[];
};
/** Cada pedido fica registrado na conta do dono. */
export const getSharedFinance = (id: string, month: string) =>
  request<SharedFinance>(`/shared/${encodeURIComponent(id)}/finance?month=${month}`);

// Relatório do mês para a família (ADR 0047): só somas, em reais.
export type ReportWorth = {
  month: string;
  /** Bolsa pelo custo, renda fixa e outros pelo último saldo. */
  investments: string;
  /** Nulos sem a permissão de Finanças. */
  accounts: string | null;
  cards: string | null;
  total: string;
};
export type FamilyReport = {
  month: string;
  /** Nulos no relatório da própria pessoa. */
  portfolio_name: string | null;
  owner_email: string | null;
  worth: ReportWorth | null;
  previous: ReportWorth | null;
  /** Há algo em dólar, que ficou fora do patrimônio. */
  has_dollars: boolean;
  income: { currency: CurrencyCode; amount: string }[];
  /** Média mensal de proventos em reais, hoje. */
  monthly_income: string;
  goals: { kind: GoalKind; target: string; target_month: string | null }[];
  finance: SharedFinance | null;
};
/** `shareId` nulo = o da própria pessoa; o de outra fica registrado na conta dela. */
export const getFamilyReport = (shareId: string | null, month: string) =>
  request<FamilyReport>(
    `${shareId === null ? "/family/report" : `/shared/${encodeURIComponent(shareId)}/report`}?month=${month}`,
  );

// Visão consolidada da família (ADR 0021): o que é seu somado ao que compartilharam.
export type FamilyClass = {
  currency: CurrencyCode;
  asset_class: AssetClass;
  current_value: string;
};
export type FamilyPerson = {
  is_self: boolean;
  /** De quem compartilhou; nulo para você. */
  email: string | null;
  portfolios: { name: string; share_id: string | null; quotes_used: boolean }[];
  classes: FamilyClass[];
};
export type FamilyOverview = {
  quotes_requested: boolean;
  people: FamilyPerson[];
  /** Compartilhadas que ficaram fora da soma (teto diário de aberturas). */
  skipped: { share_id: string; portfolio_name: string; owner_email: string; reason: string }[];
};
/** Cada carteira alheia somada fica registrada na conta de quem compartilhou. */
export const getFamilyOverview = (quotes: boolean) =>
  request<FamilyOverview>(`/family/overview${quotes ? "?quotes=true" : ""}`);
// Comprovantes dos lançamentos de Finanças (PDF ou imagem, até 2 MB), cifrados na API.
export type Receipt = {
  id: string;
  transaction_id: string;
  kind: "pdf" | "png" | "jpeg" | "webp";
  size_bytes: number;
  /** Nome montado pela API (o nome enviado não é guardado). */
  file_name: string;
  created_at: string;
};
export const listReceipts = (transactionId: string) =>
  request<Receipt[]>(`/finance/transactions/${encodeURIComponent(transactionId)}/attachments`);
export function addReceipt(transactionId: string, file: File): Promise<Receipt> {
  const body = new FormData();
  body.append("file", file);
  return request<Receipt>(
    `/finance/transactions/${encodeURIComponent(transactionId)}/attachments`,
    { method: "POST", body },
  );
}
/** O arquivo, sempre como download (a API manda `attachment` e `no-store`). */
export async function downloadReceipt(receipt: Receipt): Promise<ExportedFile> {
  const response = await send(`/finance/attachments/${encodeURIComponent(receipt.id)}`, {
    cache: "no-store",
  });
  return { blob: await response.blob(), fileName: receipt.file_name };
}
export const deleteReceipt = (id: string) =>
  request<void>(`/finance/attachments/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Administração (ADR 0033): só contas marcadas no servidor; as outras recebem 404. ---

/** `code` do 403 quando a tela venceu: pede a senha e o código de novo. */
export const ADMIN_LOCKED_CODE = "admin_locked";

export type AdminAccess = { unlocked_until: string | null };
export type AdminPerson = {
  id: string;
  email: string;
  created_at: string;
  admin: boolean;
  two_factor: boolean;
  passkeys: number;
  devices: { device: string | null; last_seen_at: string }[];
};
export type AdminInvite = {
  code: string;
  created_at: string;
  expires_at: string;
  used_at: string | null;
};
export type AdminHealth = {
  version: string;
  database_current: boolean;
  encryption_ready: boolean;
  invite_only: boolean;
  two_factor_required: boolean;
  backup_configured: boolean;
  backup_encrypted: boolean;
  backup_copy_configured: boolean;
  last_backup_at: string | null;
};
export type AdminAuditEvent = { email: string; action: string; created_at: string };

export const adminAccess = () => request<AdminAccess>("/admin/access");
export const adminUnlock = (password: string, code: string) =>
  postJson<AdminAccess>("/admin/unlock", { password, code });
export const adminLock = () => request<void>("/admin/lock", { method: "POST" });
export const adminPeople = () => request<AdminPerson[]>("/admin/people");
export const adminInvites = () => request<AdminInvite[]>("/admin/invites");
export const adminHealth = () => request<AdminHealth>("/admin/health");
export const adminAudit = () => request<AdminAuditEvent[]>("/admin/audit");
export const adminResetLink = (personId: string) =>
  request<{ token: string }>(`/admin/people/${personId}/reset-link`, { method: "POST" });
export const adminDisableTwoFactor = (personId: string) =>
  request<void>(`/admin/people/${personId}/disable-2fa`, { method: "POST" });
export const adminEndSessions = (personId: string) =>
  request<{ ended: number }>(`/admin/people/${personId}/end-sessions`, { method: "POST" });
export const adminCreateInvite = () =>
  request<{ token: string }>("/admin/invites", { method: "POST" });
export const adminRevokeInvite = (code: string) =>
  request<void>(`/admin/invites/${encodeURIComponent(code)}`, { method: "DELETE" });
export const adminBackup = () =>
  request<{ last_backup_at: string | null; copied: boolean | null }>("/admin/backup", {
    method: "POST",
  });

// Por que comprei (H10): o motivo de cada compra e o dia de reler.
export type PurchaseReason = {
  id: string;
  ticker: string;
  bought_on: string;
  reason: string;
  reread_on: string;
};
const reasonUrl = (id: string) => `/purchase-reasons/${encodeURIComponent(id)}`;
export const listPurchaseReasons = () => request<PurchaseReason[]>("/purchase-reasons");
export const addPurchaseReason = (body: Pick<PurchaseReason, "ticker" | "bought_on" | "reason">) =>
  postJson<PurchaseReason>("/purchase-reasons", body);
/** "Já reli": o lembrete volta em seis meses. */
export const markReasonReread = (id: string) =>
  request<PurchaseReason>(`${reasonUrl(id)}/reread`, { method: "POST" });
export const deletePurchaseReason = (id: string) =>
  request<void>(reasonUrl(id), { method: "DELETE" });

// Garantias e notas (H12). Os campos do arquivo são nulos sem a nota.
export type Warranty = {
  id: string;
  name: string;
  bought_on: string;
  ends_on: string;
  kind: Receipt["kind"] | null;
  size_bytes: number | null;
  file_name: string | null;
};
export type WarrantyInput = Pick<Warranty, "name" | "bought_on" | "ends_on">;
const warrantyUrl = (id: string) => `/finance/warranties/${encodeURIComponent(id)}`;
export const listWarranties = () => request<Warranty[]>("/finance/warranties");
export const createWarranty = (body: WarrantyInput) =>
  postJson<Warranty>("/finance/warranties", body);
export const updateWarranty = (id: string, body: WarrantyInput) =>
  request<Warranty>(warrantyUrl(id), {
    method: "PUT",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
export const deleteWarranty = (id: string) => request<void>(warrantyUrl(id), { method: "DELETE" });
export function saveWarrantyFile(id: string, file: File): Promise<Warranty> {
  const body = new FormData();
  body.append("file", file);
  return request<Warranty>(`${warrantyUrl(id)}/file`, { method: "PUT", body });
}
export async function downloadWarrantyFile(item: Warranty): Promise<ExportedFile> {
  const response = await send(`${warrantyUrl(item.id)}/file`, { cache: "no-store" });
  return { blob: await response.blob(), fileName: item.file_name ?? "garantia" };
}

// --- Para resolver (Finanças) ------------------------------------------------------------

export type Reimbursement = {
  id: string;
  expense: FinanceTransaction;
  income: FinanceTransaction;
  amount: string;
};
/** Por que os dois combinam: o que falta de um gasto dividido, o costume ou o valor. */
export type MatchReason = "shared" | "habit" | "amount";
export type Matches = {
  items: { transaction: FinanceTransaction; reason: MatchReason | null }[];
  /** Há outros: a busca acha. */
  more: boolean;
};

export type CategoryGuess = {
  transaction_id: string;
  kind: "expense" | "income";
  /** `null`: aceitar cria a categoria. */
  category_id: string | null;
  name: string;
  /** Pelo que a pessoa já escolheu antes, ou por uma palavra do nome. */
  source: "history" | "word";
};

export type Reconciliation = {
  /** Receitas e gastos do mês, já sem o que foi devolvido. */
  totals: import("./finance").CategoryTotal[];
  /** Todas as do mês, de qualquer conta ou cartão. */
  transactions: FinanceTransaction[];
  /** Ids das do mês que ainda não dizem o que são. */
  pending: string[];
  /** O gasto que cada entrada por resolver parece devolver, para a pessoa confirmar. */
  suggestions: { income_id: string; expense: FinanceTransaction; reason: MatchReason }[];
  /** Entradas do mês que, juntas, fecham um gasto ao centavo. */
  sums: { expense: FinanceTransaction; income_ids: string[] }[];
  /** A categoria que as sem categoria parecem ter, para a pessoa confirmar. */
  guesses: CategoryGuess[];
  reimbursements: Reimbursement[];
  /** De todos os meses: gastos divididos que ainda não voltaram inteiros. */
  receivable: { expense: FinanceTransaction; missing: string }[];
  /** Quantas faltam resolver nos outros meses, do mais antigo para o mais novo. */
  other_months: { month: string; count: number }[];
};
export const getReconciliation = (month: string) =>
  request<Reconciliation>(`/finance/reconciliation?month=${encodeURIComponent(month)}`);
/** `amount` nulo: o maior possível. */
export const linkReimbursement = (expense_id: string, income_id: string, amount: string | null) =>
  postJson<{ id: string }>("/finance/reimbursements", { expense_id, income_id, amount });
/** Várias entradas que devolvem o mesmo gasto: todas ou nenhuma. */
export const linkSeveralReimbursements = (expense_id: string, income_ids: string[]) =>
  postJson<void>("/finance/reimbursements/several", { expense_id, income_ids });
export const unlinkReimbursement = (reimbursementId: string) =>
  jsonRequest<void>(`/finance/reimbursements/${id(reimbursementId)}`, "DELETE");
/** O outro lado de um reembolso, de qualquer período. */
export const getMatches = (transactionId: string, search: string) =>
  request<Matches>(
    `/finance/reconciliation/${id(transactionId)}/matches?search=${encodeURIComponent(search)}`,
  );
/** É dinheiro da pessoa que mudou de lugar (caixinha): fora dos totais. */
export const markOwnMoney = (transactionId: string) =>
  jsonRequest<void>(`/finance/reconciliation/${id(transactionId)}/own-money`, "PUT");

export type SavingsMoved = { stored: string; taken: string; count: number };
export type Savings = {
  /** Movimentos de caixinha que ainda contam como gasto ou renda, por texto do extrato. */
  found: (SavingsMoved & { pattern: string })[];
  /** O que já ficou fora dos totais no mês. */
  month: SavingsMoved;
};
export const getSavings = (month: string) =>
  request<Savings>(`/finance/savings?month=${encodeURIComponent(month)}`);
export const acceptGuesses = (items: CategoryGuess[]) =>
  postJson<void>("/finance/reconciliation/guesses", {
    items: items.map(({ transaction_id, kind, name }) => ({ transaction_id, kind, name })),
  });

/** Um resgate da caixinha e as compras que ele pagou (ou parece ter pago). */
export type BoxUse = {
  withdrawal: FinanceTransaction;
  expenses: FinanceTransaction[];
  suggested: boolean;
};
export type BoxUses = {
  items: BoxUse[];
  /** Quanto dos gastos saiu do que estava guardado, só do que já foi ligado. */
  covered: string;
};
export const getBoxUses = (month: string) =>
  request<BoxUses>(`/finance/box-uses?month=${encodeURIComponent(month)}`);
export const getBoxOptions = (withdrawalId: string) =>
  request<FinanceTransaction[]>(`/finance/box-uses/${id(withdrawalId)}/options`);
/** As compras deste resgate, no lugar das de antes; vazia desfaz. */
export const setBoxUses = (withdrawalId: string, expense_ids: string[]) =>
  jsonRequest<void>(`/finance/box-uses/${id(withdrawalId)}`, "PUT", { expense_ids });

/** Guardado e retirado (categorias fora dos totais), em reais. */
export type MovedMoney = {
  /** Os 12 meses até o escolhido, do mais antigo. */
  months: { month: string; stored: string; taken: string }[];
  /** Só do mês escolhido. */
  categories: { category_id: string; stored: string; taken: string; count: number }[];
  total_stored: string;
  total_taken: string;
};
export const getMovedMoney = (month: string) =>
  request<MovedMoney>(`/finance/moved?month=${encodeURIComponent(month)}`);

/** Por que o saldo do app não bate com o do banco. */
export type BalanceCause = {
  kind: "duplicate" | "wrong_sign" | "only_by_hand" | "other_side" | "gap" | "opening";
  /** Sozinha, zera a diferença. */
  explains: boolean;
  entries: FinanceTransaction[];
  /** Só nos dias sem lançamento. */
  start: string | null;
  end: string | null;
};
export type BalanceDay = { day: string; came_in: string; went_out: string; balance: string };
export type AccountClosing = {
  account_id: string;
  name: string;
  currency: CurrencyCode;
  opening_balance: string;
  opening_date: string;
  /** Antes do primeiro dia mostrado. */
  starting: string;
  balance: string;
  /** Um por dia, com ou sem movimento. */
  days: BalanceDay[];
  checked_on: string | null;
  bank_balance: string | null;
  /** App menos banco, no dia da conferência. */
  difference: string | null;
  /** O saldo que veio no extrato, quando ainda vale para o dia da conferência. */
  statement_balance: string | null;
  causes: BalanceCause[];
};
export type Closing = {
  month: string;
  /** O último dia do mês ou, no mês em curso, hoje. */
  as_of: string;
  over: boolean;
  closed: boolean;
  /** Todas as contas conferidas e batendo no último dia. */
  ready: boolean;
  pending: number;
  accounts: AccountClosing[];
  last_closed: string | null;
};
export const getClosing = (month: string) =>
  request<Closing>(`/finance/closing?month=${encodeURIComponent(month)}`);
export type CashAhead = {
  /** O saldo de hoje nas contas de uso, em reais. */
  start: string;
  days: {
    day: string;
    balance: string;
    items: { name: string; amount: string; kind: "recurring" | "invoice" | "entry" }[];
  }[];
  /** O primeiro dia abaixo de zero. */
  short_on: string | null;
  /** Quanto falta no pior dia. */
  missing: string;
  saved: string;
  owed: string;
};
/** `null`: a pessoa não tem conta corrente nem dinheiro cadastrados. */
export const getCashAhead = () => request<CashAhead | null>("/finance/closing/ahead");
export const checkBalance = (accountId: string, month: string, balance: string) =>
  jsonRequest<void>(`/finance/closing/accounts/${id(accountId)}/balance`, "PUT", {
    month,
    balance,
  });
export const adjustBalance = (accountId: string, month: string) =>
  postJson<{ id: string }>(`/finance/closing/accounts/${id(accountId)}/adjustment`, { month });
/** `false` reabre. */
export const closeMonth = (month: string, closed: boolean) =>
  jsonRequest<void>(`/finance/closing/${encodeURIComponent(month)}`, closed ? "PUT" : "DELETE");

export type Receivable = {
  /** `null`: gasto dividido ainda sem lembrete. */
  id: string | null;
  who: string | null;
  note: string | null;
  /** O que falta. */
  amount: string;
  currency: CurrencyCode;
  remind_on: string | null;
  monthly: boolean;
  settled_on: string | null;
  expense: FinanceTransaction | null;
  /** Desde quando a pessoa está sem o dinheiro. */
  since: string;
  given_up_on: string | null;
  /** A entrada, ainda sem resposta, que tem o nome de quem deve. */
  payment: FinanceTransaction | null;
  /** Observações. */
  details: string | null;
  /** Avulso: quando o dinheiro saiu. */
  lent_on: string | null;
  /** Até quando combinaram de pagar. */
  due_on: string | null;
  /** A entrada que quitou o avulso. */
  income: FinanceTransaction | null;
};
export type Receivables = {
  open: Receivable[];
  received: Receivable[];
  /** Os deste ano. */
  given_up: Receivable[];
};
/** `amount` nulo no gasto dividido: vale o que falta dele. */
export type ReceivableInput = {
  who: string;
  note: string | null;
  amount: string | null;
  remind_on: string;
  monthly: boolean;
  details: string | null;
  lent_on: string | null;
  due_on: string | null;
};
const receivableUrl = (receivableId: string) => `/finance/receivables/${id(receivableId)}`;
export const getReceivables = () => request<Receivables>("/finance/receivables");
/** `expense_id`: lembrete de um gasto já dividido. `origin_id`: avulso que veio deste gasto. */
export const createReceivable = (
  body: ReceivableInput,
  expense_id: string | null,
  origin_id: string | null = null,
) => postJson<{ id: string }>("/finance/receivables", { ...body, expense_id, origin_id });
/** Os lançamentos que cabem num avulso deste valor, dos mais perto do dia `near`. */
export const getReceivableEntries = (
  side: "expense" | "income",
  amount: string,
  near: string,
  search: string,
) =>
  request<FinanceTransaction[]>(
    `/finance/receivables/entries?${new URLSearchParams({ side, amount, near, search })}`,
  );
export const linkReceivable = (receivableId: string, expense_id: string) =>
  jsonRequest<void>(`${receivableUrl(receivableId)}/expense`, "PUT", { expense_id });
export const unlinkReceivable = (receivableId: string) =>
  jsonRequest<void>(`${receivableUrl(receivableId)}/expense`, "DELETE");
export const updateReceivable = (receivableId: string, body: ReceivableInput) =>
  jsonRequest<void>(receivableUrl(receivableId), "PUT", body);
export const deleteReceivable = (receivableId: string) =>
  jsonRequest<void>(receivableUrl(receivableId), "DELETE");
/** `false` desfaz: volta a ficar em aberto. */
export const markReceived = (receivableId: string, received: boolean) =>
  jsonRequest<void>(`${receivableUrl(receivableId)}/received`, received ? "PUT" : "DELETE");
/** Recebeu por esta entrada: liga as duas. */
export const receiveWith = (receivableId: string, income_id: string) =>
  jsonRequest<void>(`${receivableUrl(receivableId)}/received`, "PUT", { income_id });
/** `false` desfaz a desistência. */
export const giveUp = (receivableId: string, given: boolean) =>
  jsonRequest<void>(`${receivableUrl(receivableId)}/given-up`, given ? "PUT" : "DELETE");

export const leaveSavingsOut = (patterns: string[]) =>
  postJson<{ changed: number }>("/finance/savings", { patterns });

// --- Lixeira (30 dias) ---------------------------------------------------------------

export type TrashItem = {
  id: string;
  kind: "trade" | "income" | "holding" | "transaction";
  /** Código do ativo, nome do investimento ou descrição do lançamento. */
  name: string;
  /** Compra ou venda; nos proventos, o tipo. */
  side: string | null;
  on_date: string | null;
  amount: string | null;
  currency: CurrencyCode | null;
  /** Quantos foram apagados de uma vez. */
  count: number;
  deleted_at: string;
  until: string;
};
export const listTrash = () => request<TrashItem[]>("/trash");
export const restoreTrash = (itemId: string) =>
  jsonRequest<void>(`/trash/${encodeURIComponent(itemId)}/restore`, "POST");
export const forgetTrash = (itemId: string) =>
  jsonRequest<void>(`/trash/${encodeURIComponent(itemId)}`, "DELETE");
export const emptyTrash = () => jsonRequest<void>("/trash", "DELETE");

// --- FGTS (fora do patrimônio) ---------------------------------------------------------

export type FgtsBalance = { id: string; employer: string; on_date: string; balance: string };
export type Fgts = { total: string; balances: FgtsBalance[] };
export const getFgts = () => request<Fgts>("/fgts");
export const saveFgts = (body: Omit<FgtsBalance, "id">) => jsonRequest<void>("/fgts", "PUT", body);
export const deleteFgts = (balanceId: string) =>
  jsonRequest<void>(`/fgts/${encodeURIComponent(balanceId)}`, "DELETE");

// --- Teto por etiqueta (Finanças) --------------------------------------------------------

export type TagLimit = {
  id: string;
  tag: string;
  amount: string;
  starts_on: string | null;
  ends_on: string | null;
  spent: string;
  /** Negativo quando passou do teto. */
  left: string;
};
export const listTagLimits = () => request<TagLimit[]>("/finance/tag-limits");
export const saveTagLimit = (body: Pick<TagLimit, "tag" | "amount" | "starts_on" | "ends_on">) =>
  jsonRequest<void>("/finance/tag-limits", "PUT", body);
export const deleteTagLimit = (limitId: string) =>
  jsonRequest<void>(`/finance/tag-limits/${encodeURIComponent(limitId)}`, "DELETE");

// --- De onde resgatar primeiro (caso rf-003) -----------------------------------------------

export type RedeemPart = { gross: string; iof: string; income_tax: string; net: string };
export type RedeemCandidate = {
  id: string;
  name: string;
  is_emergency_reserve: boolean;
  maturity_date: string | null;
  source: "treasury" | "curve" | "balance";
  total: RedeemPart;
  tax_pct: string;
  next_drop: { day: string; saving: string } | null;
  take: RedeemPart | null;
};
export type RedeemOrder = {
  items: RedeemCandidate[];
  /** Fora da fila: sem a tributação, ou tributado sem saldo informado. */
  unknown: { id: string; name: string; reason: "tax" | "balance" }[];
  missing: string;
};
export const getRedeemOrder = (quotes: boolean, amount?: string) => {
  const query = new URLSearchParams({ quotes: String(quotes) });
  if (amount) query.set("amount", amount);
  return request<RedeemOrder>(`/holdings/redeem-order?${query}`);
};

// --- Investimentos do banco contra os do app (Open Finance) ----------------------------------

export type BankInvestments = {
  same: number;
  different: { code: string; name: string; bank_quantity: string; app_quantity: string }[];
  uncompared: { name: string; balance: string | null; currency: CurrencyCode }[];
};
export const compareBankInvestments = () =>
  jsonRequest<BankInvestments>("/finance/bank/investments", "POST");

/** Avisar no celular quando o dólar (PTAX) chegar a este valor ou menos; nulo desliga. */
export const setDollarNotice = (dollar_below: string | null) =>
  jsonRequest<void>("/phone-notices/dollar", "PUT", { dollar_below });

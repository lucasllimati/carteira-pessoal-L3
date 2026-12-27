/** Importação de arquivos, notas de corretagem, aluguel e a planilha da carteira. */
import { attachmentName, type ExportedFile, request, send } from "./client";
import type { IncomeEventItem } from "./income";
import type { LineError } from "./portfolio";
import type { TradeItem } from "./trades";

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

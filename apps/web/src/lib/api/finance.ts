/** Contas, lançamentos, categorias, regras, extratos e comprovantes. */
import type { CurrencyCode } from "../format";
import type { PaymentWay } from "./budget";
import type { EntryDebt, Payable } from "./payables";
import { type ExportedFile, id, jsonRequest, postJson, request, send } from "./client";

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
  /** `bank`: ligada ao Open Finance; `bank_off`: já foi; `file`: extrato importado. */
  source: "bank" | "bank_off" | "file" | "manual";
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
  /** Quando aconteceu de verdade, se a pessoa disse; só informa. */
  reference_on: string | null;
  /** O que a pessoa quer rever depois e, se disse, o dia. */
  reminder: string | null;
  reminder_on: string | null;
  /** A forma de pagamento que a pessoa disse; `null` = a do texto do banco. */
  paid_with: PaymentWay | null;
  /** Quem tem a ver com ele: só marca, não divide nem cobra. */
  related: string[];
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

/** A fatura (AAAA-MM) em que a compra no cartão caiu; `null` volta à do dia do fechamento. */
export const setTransactionInvoice = (id: string, month: string | null) =>
  jsonRequest<void>(`/finance/transactions/${encodeURIComponent(id)}/invoice`, "PUT", { month });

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
  /** Compra separada de uma fatura: o pagamento de que ela saiu. */
  payment: FinanceTransaction | null;
  /** O que a pessoa devia e este lançamento pagou. */
  debts: Payable[];
  /** A regra que vale nele, mesmo quando a pessoa escolheu outra categoria. */
  rule: FinanceRule | null;
};
/** O outro lado que ainda não está no app: é criado já ligado. Valores sem sinal. */
export type MissingEntry = {
  account_id: string;
  posted_on: string;
  amount: string;
  description: string;
  /** Quanto dele a ligação cobre. */
  link: string;
  category_id: string | null;
  subcategory_id: string | null;
  note: string | null;
  who: string | null;
  /** O que não voltou fica a receber de `who`, com lembrete neste dia. */
  rest_on: string | null;
  /** O pagamento de fatura em que a compra está. */
  payment_id: string | null;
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
  /** `who`: quem pagou, numa ligação nova. */
  links: { other_id: string; amount: string | null; who?: string | null }[] | null;
  missing: MissingEntry[];
  reference_on: string | null;
  /** As dívidas que ele paga; `null`: deixa como está. */
  debts: EntryDebt[] | null;
  /** Texto vazio tira o lembrete; `null` deixa como está. */
  reminder: { text: string; on: string | null } | null;
  related: string[] | null;
  /** "auto" volta à do texto do banco; `null` deixa como está. */
  paid_with: PaymentWay | "auto" | null;
};
export type EntryRepeat =
  | { kind: "installments"; count: number; number: number }
  | { kind: "every"; months: number; end: string | null };
/** Os lançamentos com lembrete, de qualquer mês. */
export const getReminders = () => request<FinanceTransaction[]>("/finance/reminders");
export const setReminder = (entryId: string, text: string, on: string | null) =>
  jsonRequest<void>(`/finance/reminders/${id(entryId)}`, "PUT", { text, on });
export const clearReminder = (entryId: string) =>
  jsonRequest<void>(`/finance/reminders/${id(entryId)}`, "DELETE");
/** Os nomes que a pessoa já usou em dívidas, divisões e lançamentos. */
export const getKnownPeople = () => request<string[]>("/finance/reminders/people");
export const getEntry = (entryId: string) => request<Entry>(`/finance/entries/${id(entryId)}`);
export const createEntry = (body: EntryInput & { repeat: EntryRepeat | null }) =>
  postJson<{ id: string }>("/finance/entries", body);
/** O que a API entendeu de "mercado 120 ontem"; nada foi gravado. */
export type EntryPhrase = {
  name: string;
  /** Sem sinal; o total da compra. `null`: a frase não diz e não há um igual. */
  amount: string | null;
  direction: "in" | "out";
  posted_on: string;
  /** `null`: não dá para ter certeza. */
  account_id: string | null;
  category_id: string | null;
  subcategory_id: string | null;
  installments: number | null;
  paid_with: PaymentWay | null;
  amount_from_last: boolean;
  /** O último com o mesmo nome. */
  last: FinanceTransaction | null;
  /** O mesmo valor em dias próximos: pode já ser este. */
  similar: FinanceTransaction | null;
};
export const readEntryPhrase = (text: string) =>
  postJson<EntryPhrase>("/finance/entries/phrase", { text });
export const updateEntry = (entryId: string, body: EntryInput) =>
  jsonRequest<void>(`/finance/entries/${id(entryId)}`, "PUT", body);

/** O que muda em vários de uma vez; o que não vem fica como está. */
export type SeveralChanges = {
  category_id?: string;
  subcategory_id?: string;
  is_fixed?: boolean;
  reconciled?: boolean;
  add_tags?: string[];
  paid_with?: PaymentWay | "auto";
};
/** Todos ou nenhum. */
export const updateEntries = (ids: string[], changes: SeveralChanges) =>
  jsonRequest<void>("/finance/entries/several", "PUT", { ids, ...changes });

/** O que a tabela muda num lançamento. Vão sempre todos: é também o desfazer. */
export type EntryFields = Pick<
  FinanceTransaction,
  | "id"
  | "category_id"
  | "category_source"
  | "subcategory_id"
  | "is_fixed"
  | "reconciled"
  | "tags"
  | "title"
> & {
  /** "auto" = a do texto do banco. */
  paid_with: PaymentWay | "auto";
};
/** Todos ou nenhum. */
export const setEntryFields = (items: EntryFields[]) =>
  jsonRequest<void>("/finance/entries/fields", "PUT", { items });

/** O outro lado de um lançamento: a outra conta da transferência, o gasto ou a devolução. */
export type EntryLink = {
  transaction_id: string;
  kind: "transfer" | "refund";
  other: FinanceTransaction;
  amount: string;
};
export const listEntryLinks = (month: string, wholeYear: boolean) =>
  request<EntryLink[]>(`/finance/entry-links?month=${month}&whole_year=${wholeYear}`);

/** `money`: o resgate da caixinha ou a entrada que pagou a compra. */
export type LinkKind = "refund" | "transfer" | "money" | "checked";
/** Quantos vínculos de cada tipo o mês tem. */
export type MonthLinks = Record<LinkKind, number>;
export const getMonthLinks = (month: string) =>
  request<MonthLinks>(`/finance/month-links?month=${month}`);
export const clearMonthLinks = (month: string, kinds: LinkKind[]) =>
  postJson<{ cleared: number }>("/finance/month-links/clear", { month, kinds });

export type Subcategory = {
  id: string;
  category_id: string;
  name: string;
  /** `null`: a da categoria. */
  nature: import("../finance").Nature | null;
  is_fixed: boolean;
  /** Quando usar; sem texto na que a pessoa criou. */
  help?: string | null;
};
export type SubcategoryInput = Pick<Subcategory, "name" | "nature" | "is_fixed">;
export const listSubcategories = () => request<Subcategory[]>("/finance/subcategories");
export const createSubcategory = (category_id: string, body: SubcategoryInput) =>
  postJson<{ id: string }>("/finance/subcategories", { ...body, category_id });
export const updateSubcategory = (subcategoryId: string, body: SubcategoryInput) =>
  jsonRequest<void>(`/finance/subcategories/${id(subcategoryId)}`, "PUT", body);
export const deleteSubcategory = (subcategoryId: string) =>
  jsonRequest<void>(`/finance/subcategories/${id(subcategoryId)}`, "DELETE");
/** Subcategoria pronta. `has_category` falsa: escolher cria também a categoria. */
export type StarterItem = {
  kind: "expense" | "income";
  category: string;
  name: string;
  is_fixed: boolean;
  has_category: boolean;
  owned: boolean;
  help?: string | null;
};
export const getStarter = () => request<StarterItem[]>("/finance/starter");
/** `fill`: põe a subcategoria no que já está no app, só onde falta. */
export const createStarter = (items: StarterItem[], fill: boolean) =>
  postJson<{ created: number; filled: number }>("/finance/starter", {
    items: items.map(({ kind, category, name }) => ({ kind, category, name })),
    fill,
  });
export const setCategoryNature = (categoryId: string, nature: import("../finance").Nature | null) =>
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
  totals: import("../finance").CategoryTotal[];
  transfer_suggestions: number;
  /** Receitas e gastos dos 6 meses até `month`, por moeda (mês sem movimento zerado). */
  trend: import("../finance").FinanceMonthFlow[];
  /** Os 12 meses fechados antes de `month`: a base única do gasto médio. */
  closed: import("../finance").FinanceMonthFlow[];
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

export const listFinanceAccounts = () => request<FinanceAccount[]>("/finance/accounts");
export const createFinanceAccount = (input: FinanceAccountInput) =>
  postJson<{ id: string }>("/finance/accounts", input);
export const updateFinanceAccount = (accountId: string, input: FinanceAccountInput) =>
  jsonRequest<void>(`/finance/accounts/${id(accountId)}`, "PUT", input);
/** Só o nome da conta. */
export const renameFinanceAccount = (accountId: string, name: string) =>
  jsonRequest<void>(`/finance/accounts/${id(accountId)}/name`, "PUT", { name });
export const deleteFinanceAccount = (accountId: string, confirmation?: string) =>
  jsonRequest<void>(
    `/finance/accounts/${id(accountId)}`,
    "DELETE",
    confirmation ? { confirmation } : undefined,
  );

export const listFinanceCategories = () =>
  request<import("../finance").FinanceCategory[]>("/finance/categories");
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
  postJson<{ rule_id: string | null; recategorized: number }>("/finance/rules", {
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

/** Comprovantes do ano: saúde, educação, previdência e a etiqueta "irpf". Só junta. */
export type FolderGroup = {
  name: string;
  entries: { entry: FinanceTransaction; receipts: number }[];
};
export const getIrpfFolder = (year: number) =>
  request<FolderGroup[]>(`/finance/irpf-folder?year=${year}`);
export async function downloadIrpfFolder(year: number): Promise<ExportedFile> {
  const response = await send(`/finance/irpf-folder/zip?year=${year}`, { cache: "no-store" });
  return { blob: await response.blob(), fileName: `comprovantes-${year}.zip` };
}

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

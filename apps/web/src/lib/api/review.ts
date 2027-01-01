/** Para resolver: conciliação, a receber, caixinhas e fechamento. */
import type { CurrencyCode } from "../format";
import { id, jsonRequest, postJson, request } from "./client";
import type { FinanceTransaction } from "./finance";
import type { IncomeKind } from "./income";

// --- Para resolver (Finanças) ------------------------------------------------------------

export type Reimbursement = {
  id: string;
  expense: FinanceTransaction;
  income: FinanceTransaction;
  amount: string;
};
/** Por que os dois combinam: estorno da loja no cartão, o que falta de um gasto dividido, o costume ou o valor. */
export type MatchReason = "refund" | "shared" | "habit" | "amount";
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
  totals: import("../finance").CategoryTotal[];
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
  categories: {
    /** `null`: transferido para a conta da corretora, `account_id`. */
    category_id: string | null;
    account_id: string | null;
    stored: string;
    taken: string;
    count: number;
  }[];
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
export const getCashAhead = (days = 45) =>
  request<CashAhead | null>(`/finance/closing/ahead?days=${days}`);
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
/** O que alguém adiantou numa entrada e ainda não foi usado. */
export type IncomeCredit = {
  id: string;
  who: string;
  amount: string;
  income_id: string;
  received_on: string;
  /** A compra parcelada que ele espera; `null` = serve para o próximo gasto. */
  purchase: string | null;
};
/** Um lembrete ou, sem ele, o gasto dividido. `whole`: a compra parcelada inteira. */
export type SettleItem = {
  receivable_id: string | null;
  expense_id: string | null;
  amount: string | null;
  whole: boolean;
};
export type SettleInput = {
  income_id?: string;
  credit_id?: string;
  items: SettleItem[];
  /** A sobra fica como crédito desta pessoa; `null` = é renda. */
  keep_for: string | null;
};
export type Settled = { paid: string; advanced: string; left: string; kept: boolean };
export type Receivables = {
  credits: IncomeCredit[];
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
/** Os gastos passam a ser desta pessoa: todos ou nenhum. */
export const assignExpenses = (who: string, expense_ids: string[], remind_on: string) =>
  postJson<void>("/finance/receivables/assign", { who, expense_ids, remind_on });
/** O mesmo dia de cobrar em vários: todos ou nenhum. */
export const remindAll = (receivable_ids: string[], remind_on: string) =>
  jsonRequest<void>("/finance/receivables/remind", "PUT", { receivable_ids, remind_on });
/** Uma entrada (ou um crédito) paga vários de uma vez: tudo ou nada. */
export const settle = (body: SettleInput) => postJson<Settled>("/finance/receivables/settle", body);
/** Não era adiantamento: volta a ser da entrada. */
export const releaseCredit = (creditId: string) =>
  jsonRequest<void>(`/finance/receivables/credits/${id(creditId)}`, "DELETE");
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

// --- Pessoas com quem se divide ----------------------------------------------------------

export type PersonLine = {
  on: string;
  kind: "spent" | "paid";
  amount: string;
  /** `null`: avulso sem lançamento. */
  entry: FinanceTransaction | null;
  note: string | null;
};
export type Person = {
  who: string;
  spent: string;
  paid: string;
  /** Gastou menos pagou. */
  owed: string;
  /** Adiantou e ainda não foi usado. */
  credit: string;
  lines: PersonLine[];
};
export type People = { people: Person[]; other_currency: number };
export const getPeople = () => request<People>("/finance/people");

/** Divisão de sempre: os gastos novos da loja ou do cartão chegam divididos. */
export type SplitRule = {
  id: string;
  who: string;
  pattern: string | null;
  account_id: string | null;
  own_pct: string;
};
export type SplitRuleInput = Omit<SplitRule, "id">;
const splitUrl = (ruleId: string) => `/finance/split-rules/${id(ruleId)}`;
export const listSplitRules = () => request<SplitRule[]>("/finance/split-rules");
export const createSplitRule = (body: SplitRuleInput) =>
  postJson<{ id: string }>("/finance/split-rules", body);
export const updateSplitRule = (ruleId: string, body: SplitRuleInput) =>
  jsonRequest<void>(splitUrl(ruleId), "PUT", body);
export const deleteSplitRule = (ruleId: string) => jsonRequest<void>(splitUrl(ruleId), "DELETE");
const existingUrl = (ruleId: string, since: string) =>
  `${splitUrl(ruleId)}/existing?since=${encodeURIComponent(since)}`;
/** Quantos gastos já lançados a divisão pegaria desde um dia. */
export const countSplitExisting = (ruleId: string, since: string) =>
  request<{ count: number }>(existingUrl(ruleId, since));
export const splitExisting = (ruleId: string, since: string) =>
  jsonRequest<{ count: number }>(existingUrl(ruleId, since), "POST");

// --- Investimentos e o dinheiro no banco -------------------------------------------------

export type InvestmentMatches = {
  incomes: {
    ticker: string;
    pay_date: string;
    amount: string;
    estimated: boolean;
    entry: FinanceTransaction | null;
  }[];
  darfs: {
    /** Mês de apuração (AAAA-MM). */
    period: string;
    amount: string;
    due_date: string | null;
    /** `null`: ainda em aberto no app. */
    paid_on: string | null;
    entry: FinanceTransaction | null;
  }[];
  /** Compras menos vendas e o que foi para a renda fixa no mês. */
  invested: string;
  /** O que saiu do banco para guardar ou investir, menos o que voltou. */
  sent: string;
  sent_entries: FinanceTransaction[];
  /** Parecem ir para a corretora e ainda não dizem o que são. */
  to_confirm: FinanceTransaction[];
};
export const getInvestmentMatches = (month: string) =>
  request<InvestmentMatches>(`/finance/investment-matches?month=${encodeURIComponent(month)}`);
/** Todos ou nenhum: arruma categoria, nome e conferido; o DARF em aberto fica pago. */
export const acceptInvestmentMatches = (month: string, transaction_ids: string[]) =>
  jsonRequest<void>("/finance/investment-matches/accept", "POST", { month, transaction_ids });

// --- O extrato da corretora e os proventos ------------------------------------------------

export type BrokerCredit = {
  transaction_id: string;
  account_id: string;
  ticker: string;
  /** "outro" num reembolso: não deu para saber se era dividendo ou JCP. */
  kind: IncomeKind;
  /** Ação alugada: quem alugou devolveu o provento. */
  reimbursement: boolean;
  paid_on: string;
  amount: string;
  quantity: string | null;
  status: "registered" | "different" | "estimated" | "missing";
  /** O valor que está em Proventos. */
  recorded: string | null;
};
export type AbsentIncome = {
  ticker: string;
  kind: IncomeKind;
  reimbursement: boolean;
  pay_date: string;
  amount: string;
  estimated: boolean;
};
export type BrokerCredits = {
  credits: BrokerCredit[];
  /** Está em Proventos e não apareceu no extrato. */
  absent: AbsentIncome[];
  /** O primeiro provento lido no extrato, no último ano. */
  since: string | null;
  /** Linhas reconhecidas e ainda sem categoria. */
  loose: number;
};
export const getBrokerCredits = () => request<BrokerCredits>("/finance/broker-credits");
/** Todos ou nenhum: lança o que falta e troca o estimado pelo valor que caiu. */
export const registerBrokerCredits = (transaction_ids: string[]) =>
  jsonRequest<{ done: number }>("/finance/broker-credits/register", "POST", { transaction_ids });
export const arrangeBrokerEntries = () =>
  jsonRequest<{ done: number }>("/finance/broker-credits/arrange", "POST");

// --- Repetidos que já entraram -----------------------------------------------------------

/** `drop` é o que dá para apagar; o que veio de arquivo fica. */
export type RepeatedPair = { keep: FinanceTransaction; drop: FinanceTransaction };
export const listRepeated = (month: string) =>
  request<RepeatedPair[]>(`/finance/duplicates?month=${encodeURIComponent(month)}`);
const pairIds = (pair: RepeatedPair) => ({ keep_id: pair.keep.id, drop_id: pair.drop.id });
/** Apaga o repetido; o que fica recebe a categoria, o nome e a observação que só ele tinha. */
export const dropRepeated = (pair: RepeatedPair) =>
  jsonRequest<void>("/finance/duplicates/drop", "POST", pairIds(pair));
/** São diferentes: os dois ficam conferidos e o aviso não volta. */
export const keepRepeated = (pair: RepeatedPair) =>
  jsonRequest<void>("/finance/duplicates/keep", "POST", pairIds(pair));

// --- O que mudou num lançamento ----------------------------------------------------------

export type EntryChange = {
  changed_at: string;
  field: string;
  /** Nulos dos dois lados no nome, na observação e na descrição: só se sabe que mudaram. */
  before: string | null;
  after: string | null;
};
export const listEntryChanges = (id: string) =>
  request<EntryChange[]>(`/finance/transactions/${encodeURIComponent(id)}/changes`);

// --- O IOF junto da compra no exterior ---------------------------------------------------

export type PurchaseTax = { tax: FinanceTransaction; purchase: FinanceTransaction };
export const listForeignTaxes = (month: string) =>
  request<PurchaseTax[]>(`/finance/foreign-tax?month=${encodeURIComponent(month)}`);
/** `together`: o IOF recebe a categoria e o nome da compra; senão, só fica conferido. */
export const answerForeignTax = (month: string, tax_id: string, together: boolean) =>
  jsonRequest<void>("/finance/foreign-tax", "POST", { month, tax_id, together });

/** Apuração mensal, declaração anual e datas do ano. */
import type { CurrencyCode } from "../format";
import { type LegalSource, request } from "./client";
import type { AssetClass } from "./portfolio";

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

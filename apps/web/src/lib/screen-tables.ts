/** As colunas que cada tela leva para a planilha (`components/table-download.tsx`). */
import type { AnnualReport } from "./annual-report";
import type {
  Holding,
  IncomeEventItem,
  IncomeKind,
  PortfolioReturns,
  Position,
  TaxMonth,
  TradeItem,
} from "./api";
import { classNameOf } from "./class-key";
import type { FundRow } from "./fund-panel";
import type { MonthClose } from "./month-close";
import type { StockRow } from "./stock-panel";
import type { Column } from "./table-csv";

const yes = (value: boolean) => (value ? "sim" : "não");
const fixed = (value: number | null) => (value === null ? null : value.toFixed(2));

export const POSITION_COLUMNS: Column<Position>[] = [
  { label: "Código", of: (p) => p.ticker },
  { label: "Nome", of: (p) => p.name },
  { label: "Classe", of: (p) => classNameOf(p) },
  { label: "Moeda", of: (p) => p.currency },
  { label: "Quantidade", kind: "number", of: (p) => p.quantity },
  { label: "Preço médio", kind: "number", of: (p) => p.average_cost },
  { label: "Valor aplicado", kind: "number", of: (p) => p.total_cost },
  { label: "Cotação", kind: "number", of: (p) => p.market_price },
  { label: "Valor atual", kind: "number", of: (p) => p.market_value },
  { label: "Resultado pela cotação", kind: "number", of: (p) => p.unrealized_profit },
  { label: "Variação (%)", kind: "number", of: (p) => p.unrealized_pct },
  { label: "Proventos recebidos", kind: "number", of: (p) => p.income_received },
  { label: "Resultado com proventos", kind: "number", of: (p) => p.total_return },
  { label: "Rentabilidade (%)", kind: "number", of: (p) => p.total_return_pct },
  { label: "Peso na parte da moeda (%)", kind: "number", of: (p) => p.weight_pct },
  { label: "Meta na classe (%)", kind: "number", of: (p) => p.target_pct },
  { label: "Preço teto", kind: "number", of: (p) => p.ceiling_price },
];

export const INCOME_KIND: Record<IncomeKind, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento (FII)",
  outro: "Outro",
};
const INCOME_SOURCE = { manual: "Lançado à mão", import: "Importado", auto: "Estimado" } as const;

export const INCOME_COLUMNS: Column<IncomeEventItem>[] = [
  { label: "Pagamento", kind: "date", of: (e) => e.pay_date },
  { label: "Data com", kind: "date", of: (e) => e.ex_date },
  { label: "Código", of: (e) => e.ticker },
  { label: "Tipo", of: (e) => INCOME_KIND[e.kind] },
  { label: "Moeda", of: (e) => e.currency },
  { label: "Valor", kind: "number", of: (e) => e.amount },
  { label: "Valor bruto", kind: "number", of: (e) => e.gross_amount },
  { label: "Quantidade", kind: "number", of: (e) => e.quantity },
  { label: "Por cota", kind: "number", of: (e) => e.per_share },
  { label: "Origem", of: (e) => INCOME_SOURCE[e.source] },
];

export const TRADE_COLUMNS: Column<TradeItem>[] = [
  { label: "Data", kind: "date", of: (t) => t.trade_date },
  { label: "Operação", of: (t) => (t.side === "buy" ? "Compra" : "Venda") },
  { label: "Código", of: (t) => t.ticker },
  { label: "Moeda", of: (t) => t.currency },
  { label: "Quantidade", kind: "number", of: (t) => t.quantity },
  { label: "Preço", kind: "number", of: (t) => t.unit_price },
  { label: "Custos", kind: "number", of: (t) => t.fees },
  { label: "Total", kind: "number", of: (t) => t.total },
  { label: "Corretora", of: (t) => t.institution },
  { label: "Origem", of: (t) => INCOME_SOURCE[t.source] },
];

export const HOLDING_COLUMNS: Column<Holding>[] = [
  { label: "Nome", of: (h) => h.name },
  { label: "Classe", of: (h) => classNameOf(h) },
  { label: "Instituição", of: (h) => h.institution },
  { label: "Moeda", of: (h) => h.currency },
  { label: "Taxa", of: (h) => h.rate_label },
  { label: "Vencimento", kind: "date", of: (h) => h.maturity_date },
  { label: "Aplicado", kind: "number", of: (h) => h.deposits },
  { label: "Resgatado", kind: "number", of: (h) => h.withdrawals },
  { label: "Saldo", kind: "number", of: (h) => h.current_value },
  { label: "Saldo em", kind: "date", of: (h) => h.as_of },
  { label: "Rendimento", kind: "number", of: (h) => (h.incomplete ? null : h.yield_amount) },
  { label: "Rendimento (%)", kind: "number", of: (h) => (h.incomplete ? null : h.yield_pct) },
  { label: "Reserva de emergência", of: (h) => yes(h.is_emergency_reserve) },
  { label: "Encerrado", of: (h) => yes(h.closed) },
];

export const FUND_TABLE_COLUMNS: Column<FundRow>[] = [
  { label: "Código", of: (r) => r.position.ticker },
  {
    label: "Valor atual",
    kind: "number",
    of: (r) => r.position.market_value ?? r.position.total_cost,
  },
  { label: "Cotação", kind: "number", of: (r) => r.position.market_price },
  { label: "Valor patrimonial da cota", kind: "number", of: (r) => r.report?.book_value },
  { label: "P/VP hoje", kind: "number", of: (r) => fixed(r.ratio) },
  { label: "P/VP médio", kind: "number", of: (r) => r.average?.average_price_to_book },
  { label: "Rendeu em 12 meses (%)", kind: "number", of: (r) => fixed(r.yieldPct) },
  { label: "Vacância (%)", kind: "number", of: (r) => fixed(r.vacancy) },
  { label: "Cotistas", kind: "number", of: (r) => r.report?.holders?.toString() },
  { label: "Patrimônio em 12 meses (%)", kind: "number", of: (r) => r.average?.book_change_12m },
  { label: "Mês do informe", kind: "date", of: (r) => r.report?.reference },
];

export const STOCK_TABLE_COLUMNS: Column<StockRow>[] = [
  { label: "Código", of: (r) => r.position.ticker },
  {
    label: "Valor atual",
    kind: "number",
    of: (r) => r.position.market_value ?? r.position.total_cost,
  },
  { label: "Cotação", kind: "number", of: (r) => r.position.market_price },
  { label: "Lucro por ação em 12 meses", kind: "number", of: (r) => r.report?.profit },
  { label: "Patrimônio por ação", kind: "number", of: (r) => r.report?.book_value },
  { label: "P/L", kind: "number", of: (r) => fixed(r.multiples?.priceToEarnings ?? null) },
  { label: "P/VP", kind: "number", of: (r) => fixed(r.multiples?.priceToBook ?? null) },
  {
    label: "Lucro sobre o patrimônio (%)",
    kind: "number",
    of: (r) => fixed(r.multiples?.returnOnEquity ?? null),
  },
  { label: "Rendeu em 12 meses (%)", kind: "number", of: (r) => fixed(r.yieldPct) },
  { label: "Balanço de", kind: "date", of: (r) => r.report?.reference },
];

export const RETURN_COLUMNS: Column<PortfolioReturns["months"][number]>[] = [
  { label: "Mês", kind: "date", of: (m) => `${m.month}-01` },
  { label: "Rentabilidade (%)", kind: "number", of: (m) => m.portfolio },
  { label: "CDI (%)", kind: "number", of: (m) => m.cdi },
  { label: "Ganho", kind: "number", of: (m) => m.gain },
  { label: "Dos quais proventos", kind: "number", of: (m) => m.income },
];

export const TAX_COLUMNS: Column<TaxMonth>[] = [
  { label: "Mês", kind: "date", of: (m) => `${m.month}-01` },
  { label: "Vendas de ações", kind: "number", of: (m) => m.stock_sales },
  { label: "Ações isentas no mês", of: (m) => yes(m.stock_exempt) },
  { label: "Imposto do mês", kind: "number", of: (m) => m.tax_due },
  { label: "Retido na fonte", kind: "number", of: (m) => m.withholding },
  { label: "DARF", kind: "number", of: (m) => m.darf },
  { label: "Vence em", kind: "date", of: (m) => m.due_date },
  { label: "Pago (informado)", kind: "number", of: (m) => m.payment?.total },
  { label: "A conferir", of: (m) => yes(m.uncertain) },
];

type Line = { item: string; amount: string | null };

/** O relatório anual vira uma lista: os totais primeiro, depois os proventos por ativo. */
export function annualLines(report: AnnualReport, oneClass: boolean): Line[] {
  const lines: Line[] = [
    { item: "Valor no início do ano", amount: report.start?.market ?? "0.00" },
    { item: "Dinheiro novo (compras menos vendas)", amount: report.newMoney },
    { item: "Ganho com preço e vendas", amount: report.result },
    {
      item: report.partial ? "Valor hoje" : "Valor no fim do ano",
      amount: report.end?.market ?? null,
    },
    { item: "Ganho no ano, com proventos", amount: report.gain },
    { item: "Rentabilidade (%)", amount: report.returns?.pct ?? null },
    { item: "CDI (%)", amount: report.returns?.cdi ?? null },
    { item: "Compras", amount: report.bought },
    { item: "Vendas", amount: report.sold },
    { item: "Proventos recebidos", amount: report.income },
    ...report.incomeByTicker.map((each) => ({
      item: `Proventos de ${each.ticker}`,
      amount: each.amount,
    })),
  ];
  // O imposto é da pessoa inteira: com uma classe escolhida, a tela também não mostra.
  if (oneClass) return lines;
  return [
    ...lines,
    { item: "DARF do ano", amount: report.darf },
    { item: "DARF pago (informado)", amount: report.darfPaid },
  ];
}

type CloseLine = Line & { section: string };

/** O fechamento do mês em lista, com todas as categorias de gasto (a tela mostra as maiores). */
export function closeLines(
  close: MonthClose,
  spending: { label: string; total: string }[],
): CloseLine[] {
  const part = (section: string, lines: Line[]) => lines.map((line) => ({ section, ...line }));
  return [
    ...part("Investimentos", [
      { item: "Compras na bolsa", amount: close.bought },
      { item: "Vendas na bolsa", amount: close.sold },
      { item: "Aporte do mês", amount: close.contribution?.done ?? null },
      { item: "Aporte na bolsa", amount: close.contribution?.stocks ?? null },
      { item: "Aporte em renda fixa e outros", amount: close.contribution?.holdings ?? null },
      {
        item: close.partial ? "Aplicado na bolsa até hoje" : "Aplicado na bolsa no fim do mês",
        amount: close.invested,
      },
    ]),
    ...part("Proventos", [
      { item: "Total recebido", amount: close.income },
      { item: "Dos quais estimados", amount: close.estimated },
      ...close.incomeByTicker.map((each) => ({ item: each.ticker, amount: each.amount })),
    ]),
    // Sem movimento em Finanças, a tela também não mostra números do dia a dia.
    ...(close.earned === null
      ? []
      : part("Dia a dia", [
          { item: "Entrou", amount: close.earned },
          { item: "Saiu", amount: close.spent },
          { item: close.partial ? "Sobrou até hoje" : "Sobrou", amount: close.leftover },
          { item: "Taxa de poupança (%)", amount: close.savingsRate },
        ])),
    ...part(
      "Gastos",
      spending.map((bar) => ({ item: bar.label, amount: bar.total })),
    ),
  ];
}

export const CLOSE_COLUMNS: Column<CloseLine>[] = [
  { label: "Parte", of: (line) => line.section },
  { label: "Item", of: (line) => line.item },
  { label: "Valor", kind: "number", of: (line) => line.amount },
];

export const ANNUAL_COLUMNS: Column<Line>[] = [
  { label: "Item", of: (line) => line.item },
  { label: "Valor", kind: "number", of: (line) => line.amount },
];

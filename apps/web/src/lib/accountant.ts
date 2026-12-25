/**
 * Pacote para o contador: um arquivo HTML único (abre no navegador e imprime em PDF) com
 * o que a API já apurou do ano: Bens e Direitos, rendimentos e DARFs. Nada é recalculado
 * aqui. Todo texto é escapado e o arquivo não carrega nada de fora.
 */
import type { ForeignTax, Irpf, IrpfIncomeGroup, IrpfPending, MonthlyTax } from "./api";
import { gapLines, TO_CHECK } from "./cost-gaps";
import { formatDate, formatMoney, formatQuantity } from "./format";

const ENTITIES: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};
const escape = (text: string) => text.replace(/[&<>"']/g, (char) => ENTITIES[char]);
const money = (value: string) => escape(formatMoney(value, "BRL"));

type Cell = { text: string; number?: boolean };
const text = (value: string): Cell => ({ text: escape(value) });
const amount = (value: string): Cell => ({ text: money(value), number: true });
const inCurrency = (value: string | null, currency: IrpfPending["currency"]): Cell =>
  value === null ? text("") : { text: escape(formatMoney(value, currency)), number: true };

/** Valor de 31/12 do item pendente: aplicado (renda fixa), a receber (JCP) ou custo. */
function pendingValue(item: IrpfPending): string | null {
  return item.invested ?? item.receivable ?? item.cost;
}

function table(head: string[], rows: Cell[][], empty: string): string {
  if (rows.length === 0) return `<p>${escape(empty)}</p>`;
  const header = head.map((h) => `<th>${escape(h)}</th>`).join("");
  const body = rows
    .map(
      (row) =>
        `<tr>${row.map((c) => `<td${c.number ? ' class="n"' : ""}>${c.text}</td>`).join("")}</tr>`,
    )
    .join("");
  return `<table><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table>`;
}

const SHEET: Record<string, string> = {
  isentos: "Rendimentos Isentos e Não Tributáveis",
  exclusivos: "Rendimentos Sujeitos à Tributação Exclusiva",
};

function incomeSection(title: string, group: IrpfIncomeGroup): string {
  const where = [
    group.sheet ? (SHEET[group.sheet] ?? group.sheet) : null,
    group.code ? `código ${group.code}` : null,
  ]
    .filter(Boolean)
    .join(", ");
  return `<h3>${escape(title)}: ${money(group.total)}</h3>${where ? `<p>${escape(where)}</p>` : ""}${table(
    ["Ativo", "Valor"],
    group.items.map((i) => [text(i.ticker), amount(i.amount)]),
    "Nada no ano.",
  )}`;
}

/** Vendas sem todo o custo: o contador precisa saber antes de usar os números. */
function gapSection(irpf: Irpf): string[] {
  if (irpf.cost_gaps.length === 0) return [];
  return [
    "<h2>Vendas com o custo incompleto</h2>",
    "<p>A parte que falta conta como custo zero: o lucro, o prejuízo a compensar, o imposto e a " +
      "posição em 31/12 destes ativos podem estar errados.</p>",
    table(
      ["Ativo", "O que falta"],
      gapLines(irpf.cost_gaps).map((line) => [text(line.ticker), text(line.text)]),
      "",
    ),
  ];
}

const STYLE =
  "body{font:14px/1.45 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#111}" +
  "table{width:100%;border-collapse:collapse;margin:.5rem 0 1.5rem}th,td{border-bottom:1px solid #ccc;" +
  "padding:.35rem .5rem;text-align:left;vertical-align:top}td.n{text-align:right;white-space:nowrap}";

/** O que passa para o ano seguinte: prejuízo por grupo e IRRF que sobrou. */
function carriedSection(irpf: Irpf): string[] {
  const doubt = (pool: Irpf["doubtful_losses"][number]) =>
    irpf.doubtful_losses.includes(pool) ? ` (${TO_CHECK})` : "";
  const rows: [string, string][] = [
    [`Prejuízo a compensar: ações, ETF e BDR${doubt("comum")}`, irpf.losses_end.comum],
    [`Prejuízo a compensar: FII${doubt("fii")}`, irpf.losses_end.fii],
    [`Prejuízo a compensar: day trade${doubt("day_trade")}`, irpf.losses_end.day_trade ?? "0.00"],
    ["IRRF que sobrou no ano", irpf.withholding_left_end],
  ];
  return [
    `<h2>Prejuízo e IRRF em 31/12/${irpf.year}</h2>`,
    table(
      ["O que é", "Valor"],
      rows.map(([label, value]) => [text(label), amount(value)]),
      "",
    ),
  ];
}

function lendingSection(irpf: Irpf): string[] {
  const { lending } = irpf;
  if (!lending) return [];
  return [
    "<h2>Aluguel de ações (quem emprestou)</h2>",
    table(
      ["Remuneração", "Imposto retido", "Líquido", "Observação"],
      [
        [
          amount(lending.gross),
          amount(lending.withheld),
          amount(lending.net),
          text(lending.reason),
        ],
      ],
      "",
    ),
  ];
}

/** Bens e apuração do exterior: em reais, como a aba Exterior mostra. */
function foreignSection(foreign: ForeignTax | null): string[] {
  if (!foreign || (foreign.holdings.length === 0 && foreign.totals === null)) return [];
  const { totals } = foreign;
  return [
    "<h2>Exterior</h2>",
    ...(foreign.unavailable ? [`<p>${escape(foreign.unavailable)}</p>`] : []),
    table(
      ["Ativo", "Código", `31/12/${foreign.year - 1}`, `31/12/${foreign.year}`, "Texto"],
      foreign.holdings.map((item) => [
        text(item.ticker),
        text(item.group && item.code ? `${item.group}.${item.code}` : "conferir"),
        amount(item.cost_before_brl),
        amount(item.cost_brl),
        text(
          item.cost_pending ? `${item.description} (custo incompleto: conferir)` : item.description,
        ),
      ]),
      "Nenhum bem no exterior nas duas datas.",
    ),
    ...(totals
      ? [
          table(
            ["Resultado do ano", "Perda de antes", "Base", "Crédito", "Imposto", "Perda que fica"],
            [
              [
                amount(totals.result_brl),
                amount(totals.loss_before),
                amount(totals.base),
                amount(totals.credit),
                amount(totals.tax_due),
                amount(totals.loss_after),
              ],
            ],
            "",
          ),
        ]
      : []),
    ...foreign.skipped.map((item) => `<p>${escape(`${item.ticker}: ${item.reason}`)}</p>`),
  ];
}

export function accountantReport(input: {
  irpf: Irpf;
  monthly: MonthlyTax;
  /** Exterior do ano (Lei 14.754/2023); `null` antes de 2024. */
  foreign: ForeignTax | null;
  generatedOn: string;
}): string {
  const { irpf, monthly } = input;
  const darfs = monthly.months.filter(
    (m) => m.month.startsWith(`${irpf.year}-`) && m.due_date !== null,
  );
  const exempt = irpf.income.exempt_stock_gains;
  const parts = [
    `<h1>Informações para a declaração</h1>`,
    `<p>Ano-calendário ${irpf.year}. Gerado em ${formatDate(input.generatedOn)}.</p>`,
    `<p><strong>${escape(irpf.disclaimer)}</strong></p>`,
    ...gapSection(irpf),
    "<h2>Bens e Direitos (bolsa, pelo custo)</h2>",
    table(
      ["Ativo", "Código", "Quantidade", `31/12/${irpf.year - 1}`, `31/12/${irpf.year}`, "Texto"],
      irpf.assets.map((a) => [
        text(a.ticker),
        text(a.code ?? "conferir"),
        text(formatQuantity(a.quantity)),
        amount(a.cost_before),
        amount(a.cost),
        text(a.cost_pending ? `${a.description} (custo incompleto: conferir)` : a.description),
      ]),
      "Nenhum bem de bolsa nas duas datas.",
    ),
    "<h2>Pendentes de conferência</h2>",
    table(
      ["Item", "Código provável", `31/12/${irpf.year - 1}`, `31/12/${irpf.year}`, "Motivo"],
      irpf.pending.map((p) => [
        text(p.name),
        text(p.code_hint ?? "conferir"),
        inCurrency(p.invested_before, p.currency),
        inCurrency(pendingValue(p), p.currency),
        text(p.cost_pending ? `${p.reason} (custo incompleto: conferir)` : p.reason),
      ]),
      "Nada pendente.",
    ),
    "<h2>Rendimentos</h2>",
    incomeSection("Dividendos", irpf.income.dividends),
    incomeSection("Rendimentos de fundos imobiliários", irpf.income.fii_income),
    incomeSection("Juros sobre capital próprio", irpf.income.jcp),
    incomeSection("Bonificações", irpf.income.bonus),
    `<h3>Ganhos isentos com ações: ${money(exempt.amount)}${
      exempt.uncertain ? ` (${TO_CHECK})` : ""
    }</h3>`,
    "<h3>Outros rendimentos</h3>",
    table(
      ["Ativo", "Valor", "Observação"],
      irpf.other_income.map((o) => [
        text(o.ticker),
        { text: escape(formatMoney(o.amount, o.currency)), number: true },
        text(o.reason),
      ]),
      "Nada.",
    ),
    `<h2>DARFs de ${irpf.year}</h2>`,
    table(
      ["Mês", "Apurado", "Vencimento", "Pago em", "Total pago"],
      darfs.map((m) => [
        text(`${m.month.slice(5)}/${m.month.slice(0, 4)}${m.uncertain ? ` (${TO_CHECK})` : ""}`),
        amount(m.darf),
        text(formatDate(m.due_date!)),
        text(m.payment ? formatDate(m.payment.paid_on) : "não informado"),
        m.payment ? amount(m.payment.total) : text("—"),
      ]),
      "Nenhum DARF no ano.",
    ),
    ...carriedSection(irpf),
    ...lendingSection(irpf),
    ...foreignSection(input.foreign),
  ];
  return (
    '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">' +
    "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">" +
    `<title>Declaração ${irpf.year}</title><style>${STYLE}</style></head><body>${parts.join("")}</body></html>`
  );
}

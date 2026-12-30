/**
 * A declaração por ficha do programa da Receita: o caminho, o subtotal e o texto para copiar.
 * Fichas e códigos vêm da API (tabela conferida); aqui só se junta o que ela já devolveu.
 */
import { compareDecimal } from "./analysis";
import type { Irpf, IrpfIncomeGroup } from "./api";
import { sumMoney } from "./decimal";
import { count } from "./plural";

export type SheetKey = "bens" | "isentos" | "exclusiva" | "comuns" | "fii";

export type IrpfSheet = {
  key: SheetKey;
  title: string;
  /** Onde clicar no programa, na ordem. */
  path: string[];
  /** O que entra na ficha, em poucas palavras. */
  detail: string;
  totals: { label: string; value: string }[];
  /** Linhas separadas por tabulação, para colar numa planilha ou conferir. */
  copy: string;
  /** Onde está o detalhe nesta aba. */
  href: string;
  empty: boolean;
};

const typed = (value: string) => value.replace(".", ",");
const lines = (rows: string[][]) => rows.map((row) => row.join("\t")).join("\n");
const groupRows = (group: IrpfIncomeGroup) =>
  group.items.map((item) => [
    group.code ?? "código a conferir",
    group.label ?? "",
    item.ticker,
    typed(item.amount),
  ]);

export function irpfSheets(irpf: Irpf): IrpfSheet[] {
  const { dividends, fii_income, bonus, jcp, exempt_stock_gains: gains } = irpf.income;
  const before = irpf.year - 1;
  const hasGains = compareDecimal(gains.amount, "0") > 0;
  const exempt = [dividends, fii_income, bonus].filter((group) => group.items.length > 0);
  const codes = [...exempt.map((group) => group.code), hasGains ? gains.code : null].filter(
    Boolean,
  );
  const exclusive = jcp.items.length + (irpf.lending ? 1 : 0);
  const operations = (key: "comuns" | "fii", title: string, menu: string): IrpfSheet => {
    const pools = key === "fii" ? ["fii"] : ["comum", "day_trade"];
    const months = irpf.months.flatMap((month) => {
      const found = month.pools.filter(
        (pool) => pools.includes(pool.pool) && compareDecimal(pool.result, "0") !== 0,
      );
      return found.length > 0 ? [{ month: month.month, found }] : [];
    });
    const all = months.flatMap((m) => m.found);
    return {
      key,
      title,
      path: ["Renda Variável", menu],
      detail:
        months.length === 0 ? "Nenhum resultado no ano" : count(months.length, "mês", "meses"),
      totals: [
        { label: "Resultado no ano", value: sumMoney(["0.00", ...all.map((p) => p.result)]) },
        { label: "Imposto", value: sumMoney(["0.00", ...all.map((p) => p.tax)]) },
      ],
      copy: lines(
        months.flatMap(({ month, found }) =>
          found.map((pool) => [
            month,
            pool.pool === "day_trade" ? "day trade" : "comum",
            typed(pool.result),
          ]),
        ),
      ),
      href: "#renda-variavel",
      empty: months.length === 0,
    };
  };
  return [
    {
      key: "bens",
      title: "Bens e Direitos",
      path: ["Bens e Direitos", "Novo", "Grupo e código de cada bem"],
      detail: [
        irpf.assets.length === 0
          ? "Nenhum ativo da bolsa brasileira"
          : `${count(irpf.assets.length, "ativo")} da bolsa brasileira`,
        ...(irpf.pending.length > 0
          ? [`fora desta soma: ${count(irpf.pending.length, "bem", "bens")} para conferir abaixo`]
          : []),
      ].join("; "),
      totals: [
        {
          label: `Em 31/12/${before}`,
          value: sumMoney(["0.00", ...irpf.assets.map((a) => a.cost_before)]),
        },
        {
          label: `Em 31/12/${irpf.year}`,
          value: sumMoney(["0.00", ...irpf.assets.map((a) => a.cost)]),
        },
      ],
      copy: lines(
        irpf.assets.map((a) => [
          a.code ?? "código a conferir",
          a.ticker,
          a.cnpj ?? "sem CNPJ",
          a.description,
          typed(a.cost_before),
          typed(a.cost),
        ]),
      ),
      href: "#bens",
      empty: irpf.assets.length === 0,
    },
    {
      key: "isentos",
      title: "Rendimentos isentos",
      path: [
        "Rendimentos Isentos e Não Tributáveis",
        "Novo",
        codes.length > 0 ? `Código ${codes.join(", ")}` : "Código do rendimento",
      ],
      detail:
        exempt.length === 0 && !hasGains
          ? "Nenhum rendimento isento no ano"
          : "Dividendos, FIIs, bonificação e lucro isento",
      totals: [
        {
          label: "Total",
          value: sumMoney([dividends.total, fii_income.total, bonus.total, gains.amount]),
        },
      ],
      copy: lines([
        ...exempt.flatMap(groupRows),
        ...(hasGains
          ? [[gains.code ?? "código a conferir", gains.label ?? "", "", typed(gains.amount)]]
          : []),
      ]),
      href: "#rendimentos",
      empty: exempt.length === 0 && !hasGains,
    },
    {
      key: "exclusiva",
      title: "Tributação exclusiva",
      path: [
        "Rendimentos Sujeitos à Tributação Exclusiva/Definitiva",
        "Novo",
        jcp.code ? `Código ${jcp.code}` : "Código do rendimento",
      ],
      detail: exclusive === 0 ? "Nenhum JCP nem aluguel no ano" : "JCP e aluguel de ações",
      totals: [{ label: "Total", value: sumMoney([jcp.total, irpf.lending?.net ?? "0.00"]) }],
      copy: lines([
        ...groupRows(jcp),
        ...(irpf.lending
          ? [["código a conferir", "Aluguel de ações", "", typed(irpf.lending.net)]]
          : []),
      ]),
      href: "#rendimentos",
      empty: exclusive === 0,
    },
    operations("comuns", "Operações comuns e day trade", "Operações Comuns / Day-Trade"),
    operations("fii", "Operações em FII ou Fiagro", "Operações em FII ou Fiagro"),
  ];
}

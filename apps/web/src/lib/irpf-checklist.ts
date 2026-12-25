/**
 * Lista para o IRPF (ideia D2): o que a apuração do ano já tem pronto, o que falta conferir
 * e os papéis que só a pessoa pode juntar. Nada é calculado aqui, só lido da declaração.
 */
import { compareDecimal } from "./analysis";
import type { Irpf } from "./api";
import { count } from "./plural";

export type ChecklistItem = {
  key: string;
  label: string;
  detail: string;
  /** `ready` = nada a fazer; `check` = falta algo ou precisa conferir. */
  state: "ready" | "check";
  /** Onde resolver: outra aba do Imposto ou um endereço; sem nada, está logo acima. */
  tab?: "monthly" | "foreign";
  href?: string;
};

export const PAPERS_KEY = "carteira:irpf-papers";
/** O que o app não tem como saber: a pessoa marca quando juntar. */
export const PAPERS: { key: string; label: string }[] = [
  { key: "corretoras", label: "Informes de rendimentos das corretoras e dos bancos" },
  { key: "empresas", label: "Informes das empresas e dos fundos que pagaram proventos" },
  { key: "trabalho", label: "Informe do trabalho, da aposentadoria ou do INSS" },
  { key: "saude", label: "Recibos de saúde e de educação" },
  { key: "anterior", label: "Declaração do ano passado e o recibo dela" },
];

export function irpfChecklist(irpf: Irpf): ChecklistItem[] {
  const items: ChecklistItem[] = [];
  const add = (
    where: Pick<ChecklistItem, "key" | "label" | "tab" | "href">,
    problem: string | null,
    fine = "",
  ) => items.push({ ...where, detail: problem ?? fine, state: problem ? "check" : "ready" });

  if (irpf.cost_gaps.length > 0) {
    const missing = new Set(irpf.cost_gaps.map((gap) => gap.ticker)).size;
    const text = `${count(missing, "ativo com venda", "ativos com venda")} sem todo o custo`;
    add({ key: "custos", label: "Custo das vendas" }, text);
  }
  const unnamed = irpf.assets.filter((asset) => asset.cnpj === null).length;
  if (irpf.assets.length > 0) {
    add(
      {
        key: "bens",
        label: "Bens e Direitos de bolsa",
        href: unnamed > 0 ? "/cadastro" : "#bens",
      },
      unnamed > 0 ? `${count(unnamed, "ativo", "ativos")} sem CNPJ no Cadastro` : null,
      `${count(irpf.assets.length, "ativo pronto", "ativos prontos")} para copiar`,
    );
  }
  const abroad = irpf.pending.filter((item) => item.currency === "USD").length;
  const here = irpf.pending.length - abroad;
  if (here > 0) {
    add(
      { key: "pendentes", label: "Renda fixa e outros bens", href: "#conferir" },
      `${count(here, "item", "itens")} para conferir com o informe`,
    );
  }
  if (abroad > 0) {
    add(
      { key: "exterior", label: "Bens no exterior", tab: "foreign" },
      `${count(abroad, "ativo", "ativos")} para declarar pela aba Exterior`,
    );
  }
  const { dividends, fii_income, jcp, bonus } = irpf.income;
  const paid = [dividends, fii_income, jcp, bonus].reduce((sum, g) => sum + g.items.length, 0);
  if (paid + irpf.other_income.length > 0) {
    const other = irpf.other_income.length;
    add(
      { key: "rendimentos", label: "Rendimentos", href: "#rendimentos" },
      other > 0 ? `${count(other, "provento ficou", "proventos ficaram")} fora das linhas` : null,
      "Prontos para comparar com os informes",
    );
  }
  const unpaid = irpf.months.filter(
    (month) => month.due_date !== null && compareDecimal(month.darf, "0") > 0 && !month.payment,
  ).length;
  if (irpf.months.length > 0) {
    add(
      {
        key: "darf",
        label: "Vendas e DARF",
        ...(unpaid > 0 ? { tab: "monthly" as const } : { href: "#renda-variavel" }),
      },
      unpaid > 0 ? `${count(unpaid, "guia", "guias")} sem o pagamento informado` : null,
      `${count(irpf.months.length, "mês com venda", "meses com venda")}, sem guia em aberto`,
    );
  }
  return items;
}

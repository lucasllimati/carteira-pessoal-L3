import { describe, expect, it } from "vitest";

import type { Irpf } from "./api";
import { irpfChecklist } from "./irpf-checklist";

const group = (items: unknown[] = []) => ({ items, total: "0.00" });
const EMPTY = {
  year: 2025,
  assets: [],
  pending: [],
  cost_gaps: [],
  other_income: [],
  months: [],
  income: { dividends: group(), fii_income: group(), jcp: group(), bonus: group() },
} as unknown as Irpf;
const of = (part: object) =>
  irpfChecklist({ ...EMPTY, ...part } as Irpf).map((item) => [item.key, item.state, item.detail]);

describe("lista para o IRPF", () => {
  it("ano sem nada não inventa tarefa", () => {
    expect(irpfChecklist(EMPTY)).toEqual([]);
  });

  it("diz o que está pronto", () => {
    expect(
      of({
        assets: [{ cnpj: "1" }],
        income: { ...EMPTY.income, dividends: group([{ ticker: "ITSA4" }]) },
        months: [{ due_date: "2025-04-30", darf: "10.00", payment: {} }],
      }),
    ).toEqual([
      ["bens", "ready", "1 ativo pronto para copiar"],
      ["rendimentos", "ready", "Prontos para comparar com os informes"],
      ["darf", "ready", "1 mês com venda, sem guia em aberto"],
    ]);
  });

  it("diz o que falta, com o exterior separado", () => {
    expect(
      of({
        cost_gaps: [{ ticker: "ITSA4" }, { ticker: "ITSA4" }],
        assets: [{ cnpj: null }, { cnpj: null }],
        pending: [{ currency: "BRL" }, { currency: "USD" }],
        other_income: [{}],
        months: [{ due_date: "2025-04-30", darf: "10.00", payment: null }],
      }),
    ).toEqual([
      ["custos", "check", "1 ativo com venda sem todo o custo"],
      ["bens", "check", "2 ativos sem CNPJ no Cadastro"],
      ["pendentes", "check", "1 item para conferir com o informe"],
      ["exterior", "check", "1 ativo para declarar pela aba Exterior"],
      ["rendimentos", "check", "1 provento ficou fora das linhas"],
      ["darf", "check", "1 guia sem o pagamento informado"],
    ]);
  });
});

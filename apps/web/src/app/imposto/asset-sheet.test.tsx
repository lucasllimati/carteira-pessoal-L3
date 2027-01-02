import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Irpf, IrpfAsset } from "@/lib/api";

import { AssetsCard } from "./asset-sheet";

const ITSA: IrpfAsset = {
  ticker: "ITSA4",
  asset_class: "acoes",
  code: "03.01",
  code_label: "Ações (inclusive as listadas em bolsa)",
  quantity_before: "1000",
  cost_before: "10005.00",
  quantity: "500",
  cost: "5002.50",
  description: "500 ações ITSA4, custo médio de R$ 10,00",
  cost_pending: false,
  estimated: false,
  note: null,
  cnpj: "11222333000181",
  legal_name: "Holding Exemplo S.A.",
  administrator: null,
  income: [
    { sheet: "isentos", code: "09", label: "Lucros e dividendos recebidos", amount: "50.00" },
    { sheet: "exclusivos", code: "10", label: "Juros sobre capital próprio", amount: "8.50" },
  ],
  history: [
    { year: 2024, quantity: "1000", cost: "10005.00", income: "99.00" },
    { year: 2025, quantity: "500", cost: "5002.50", income: "58.50" },
  ],
};
const HGLG: IrpfAsset = {
  ...ITSA,
  ticker: "HGLG11",
  asset_class: "fiis",
  code: "07.03",
  cnpj: null,
  legal_name: null,
  administrator: "Administradora Exemplo",
  income: [],
  history: [],
};
const data = (assets: IrpfAsset[]) => ({ year: 2025, assets }) as unknown as Irpf;
const html = (assets: IrpfAsset[], hidden = false) =>
  renderToStaticMarkup(<AssetsCard data={data(assets)} hidden={hidden} />).replace(/\u00a0/g, " ");

describe("ficha do IRPF por ativo", () => {
  it("compara os ativos e mostra os campos na ordem do programa", () => {
    const page = html([ITSA, HGLG]);

    for (const text of [
      "31/12/2024",
      "31/12/2025",
      "Proventos de 2025",
      "11.222.333/0001-81",
      "Holding Exemplo S.A.",
      "Localização",
      "Sim, código ITSA4",
      "R$ 10.005,00",
      "R$ 5.002,50",
      "R$ 58,50",
      "09 · Lucros e dividendos recebidos",
      "Rendimentos Sujeitos à Tributação Exclusiva",
      "Histórico de 2024 a 2025",
      "R$ 99,00",
      "Administradora Exemplo",
    ]) {
      expect(page).toContain(text);
    }
    expect(page).toContain('href="#ficha-ITSA4"');
    expect(page).toContain('id="ficha-HGLG11"');
  });

  it("sem CNPJ no cadastro, leva para Cadastro", () => {
    const page = html([HGLG]);

    expect(page).toContain("preencha em Cadastro");
    expect(page).toContain('href="/cadastro"');
    expect(page).toContain("Nenhum provento deste ativo");
  });

  it("com valores ocultos, nada de valor nem botão de copiar valor", () => {
    const page = html([ITSA], true);

    expect(page).not.toContain("R$ 5.002,50");
    expect(page).not.toContain("Copiar valor do código");
    expect(page).toContain("Descrição oculta.");
  });

  it("sem ativo, diz o porquê", () => {
    expect(html([])).toContain("Nenhuma ação, FII, ETF ou BDR em carteira");
  });

  it("recolhe cada ficha e oferece a busca só quando há muitos ativos", () => {
    const many = Array.from({ length: 6 }, (_, i) => ({ ...ITSA, ticker: `ABC${i}3` }));

    expect(html([ITSA])).not.toContain("Buscar ativo");
    expect(html([ITSA])).toMatch(/<details class="group"><summary/);
    expect(html(many)).toContain("Buscar ativo");
  });
});

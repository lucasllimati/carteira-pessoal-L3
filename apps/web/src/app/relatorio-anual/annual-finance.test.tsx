import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { annualFinance } from "@/lib/annual-finance";
import type { FinanceMonthFlow } from "@/lib/finance";

import { AnnualFinanceBody } from "./annual-finance";

const flow = (month: string, income: string, expense: string) =>
  ({ month, income, expense, currency: "BRL" }) as FinanceMonthFlow;

const FLOWS: FinanceMonthFlow[] = [
  flow("2025-01", "5000.00", "3000.00"),
  flow("2025-02", "5000.00", "2000.00"),
  flow("2025-03", "5000.00", "6000.00"),
];
const names = new Map([
  ["mercado", "Mercado"],
  ["lazer", "Lazer"],
]);
const categories = [
  { category_id: "mercado", total: "7000.00" },
  { category_id: null, total: "2000.00" },
  { category_id: "lazer", total: "2000.00" },
];

function render(hidden: boolean, today = "2026-12-22", year = 2025) {
  const report = annualFinance({
    year,
    today,
    flows: FLOWS,
    previousFlows: [flow("2024-05", "1000.00", "500.00")],
    categories,
  });
  return renderToStaticMarkup(
    <AnnualFinanceBody year={year} report={report} names={names} hidden={hidden} />,
  );
}

/** O leitor de tela e o olho leem o texto; o espaço depois do "R$" varia, então normaliza. */
const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/&quot;/g, '"')
    .replace(/[\s\u00a0]+/g, " ");

describe("AnnualFinanceBody", () => {
  it("mostra o que entrou, saiu e sobrou, com o ano anterior ao lado", () => {
    const out = text(render(false));
    expect(out).toContain("Entrou");
    expect(out).toContain("R$ 15.000,00");
    expect(out).toContain("R$ 11.000,00");
    expect(out).toContain("R$ 4.000,00 (sobrou)");
    expect(out).toContain("26,7%");
    expect(out).toContain("em 2024: R$ 1.000,00");
  });

  it("destaca o mês mais caro, o mais leve e os meses no azul", () => {
    const out = text(render(false));
    expect(out).toContain("Mês mais caro");
    expect(out).toContain("março de 2025");
    expect(out).toContain("gastou R$ 6.000,00");
    expect(out).toContain("Mês mais leve");
    expect(out).toContain("fevereiro de 2025");
    expect(out).toContain("2 de 3");
    expect(out).toContain("3 meses fechados com movimento");
  });

  it("lista as categorias com a fatia de cada uma, 'Sem categoria' inclusive", () => {
    const out = text(render(false));
    expect(out).toContain("Mercado");
    expect(out).toContain("63,64%");
    expect(out).toContain("Sem categoria");
    expect(out).toContain("Lazer");
  });

  it("com os valores ocultos, nenhum valor, fatia, destaque ou desenho aparece", () => {
    const html = render(true);
    const out = text(html);
    expect(out).not.toMatch(/R\$ ?\d/);
    expect(out).not.toContain("26,7%");
    expect(out).not.toContain("63,64%");
    expect(out).not.toContain("Mês mais caro");
    expect(html).not.toContain("bg-series-2");
    expect(out).toContain("Gráfico escondido junto com os valores");
  });

  it("ano sem movimento oferece o caminho para Finanças", () => {
    const html = renderToStaticMarkup(
      <AnnualFinanceBody year={2023} report={null} names={names} hidden={false} />,
    );
    expect(text(html)).toContain("Sem lançamentos em reais em Finanças em 2023.");
    expect(html).toContain('href="/financas"');
  });

  it("ano em curso avisa que vai só até hoje e não compara com o anterior", () => {
    const out = text(
      renderToStaticMarkup(
        <AnnualFinanceBody
          year={2025}
          names={names}
          hidden={false}
          report={annualFinance({
            year: 2025,
            today: "2025-03-10",
            flows: FLOWS,
            previousFlows: [flow("2024-05", "1000.00", "500.00")],
            categories,
          })}
        />,
      ),
    );
    expect(out).toContain("2025 ainda não acabou: os números vão só até hoje.");
    expect(out).not.toContain("em 2024");
  });
});

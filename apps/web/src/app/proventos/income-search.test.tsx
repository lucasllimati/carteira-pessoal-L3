import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { IncomeSearchPanel } from "./income-search";

vi.mock("@/components/portfolio-provider", () => ({
  usePortfolio: () => ({
    hidden: false,
    quotes: true,
    retry: async () => undefined,
    session: { kind: "signed-in", account: { email: "ana@example.com" } },
  }),
}));

describe("IncomeSearchPanel", () => {
  const html = renderToStaticMarkup(<IncomeSearchPanel onDone={async () => undefined} />);

  it("é uma busca só, com a B3 primeiro e o Yahoo para o que a B3 não cobre", () => {
    expect(html).toContain("Buscar proventos");
    expect(html).toContain("Busca na B3 os proventos anunciados");
    expect(html).toContain("o que a B3 não cobre");
    expect(html).not.toContain("Conferir com o Yahoo");
    expect(html).not.toContain("Buscar proventos na B3");
  });

  it("avisa o que sai da máquina e o que só grava com confirmação", () => {
    expect(html).toContain("Envia só os códigos dos ativos");
    expect(html).toContain("só entra depois da sua confirmação");
  });

  it("começa pelos meses recentes, com datas livres e a busca automática desligada", () => {
    expect(html).toContain('<option value="recent" selected="">Mês passado e este</option>');
    expect(html).toContain("Escolher as datas");
    expect(html).toContain("Buscar sozinho todo dia");
    expect(html).not.toContain('checked=""');
    const first = renderToStaticMarkup(
      <IncomeSearchPanel firstTime onDone={async () => undefined} />,
    );
    expect(first).toContain('<option value="240" selected="">');
  });

  it("antes da busca, não mostra ações nem diferenças", () => {
    expect(html).not.toContain("Completar");
    expect(html).not.toContain("Diferenças com o Yahoo");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import type { Holding } from "@/lib/api";

import { FixedOverview, insideSlices } from "./fixed-overview";

const holding = (over: Partial<Holding>) =>
  ({
    id: "a",
    name: "Viagem",
    asset_class: "renda_fixa",
    currency: "BRL",
    institution: "Banco A",
    current_value: "3000.00",
    closed: false,
    maturity_date: null,
    rate_label: null,
    is_box: true,
    projection: { value_today: null, at_maturity: null, annual_pct: "13.65" },
    ...over,
  }) as Holding;
const HOLDINGS = [
  holding({}),
  holding({
    id: "b",
    name: "CDB Banco B",
    is_box: false,
    current_value: "1000.00",
    projection: null,
  }),
];
const text = (start: "where" | "yield" | "next", hidden = false, holdings = HOLDINGS) =>
  renderToStaticMarkup(
    <FixedOverview holdings={holdings} hidden={hidden} onOpen={vi.fn()} start={start} />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("mostra onde está, por tipo, e quanto rende, com o que ficou sem taxa", () => {
  expect(text("where")).toMatch(/Caixinhas.*R\$\s3\.000,00 · 75.*CDB e RDB.*R\$\s1\.000,00 · 25/);
  expect(text("yield")).toMatch(/Viagem.*13,65% ao ano.*por mês.*Sem taxa.*CDB Banco B/);
  expect(text("next")).toMatch(/em 12 meses.*sem taxa: 1 investimento/);
});

it("oculto, sem valores; sem nada, some", () => {
  for (const view of ["where", "yield", "next"] as const)
    expect(text(view, true)).not.toMatch(/R\$\s\d|75|3\.000/);
  expect(text("where", false, [])).toBe("");
});

it("um grupo aberto vira a própria rosca, com os menores em Outros", () => {
  const items = Array.from({ length: 9 }, (_, i) =>
    holding({ id: `h${i}`, name: `Caixinha ${i}`, current_value: i === 0 ? "200.00" : "100.00" }),
  );
  const slices = insideSlices(
    { key: "caixinhas", label: "Caixinhas", total: "1000.00", percent: 60, items },
    (value) => value,
  );
  expect(slices).toHaveLength(8);
  expect(slices[0]).toMatchObject({ label: "Caixinha 0", percent: 20 });
  expect(slices[7]).toMatchObject({ label: "Outros", percent: 20, text: "200.00" });
});

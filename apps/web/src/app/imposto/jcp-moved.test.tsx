import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Irpf } from "@/lib/api";

import { JcpMovedNote } from "./annual-tax";

const MOVED = [
  { ticker: "ITSA4", pay_date: "2026-01-15", credit_date: "2025-12-20", amount: "15.00" },
];

describe("JcpMovedNote", () => {
  it("no ano do crédito diz que entra nele", () => {
    const data = { year: 2025, jcp_moved: MOVED } as Irpf;
    const html = renderToStaticMarkup(<JcpMovedNote data={data} hidden={false} />);
    expect(html).toContain("ITSA4");
    expect(html).toContain("15/01/2026");
    expect(html).toContain("20/12/2025");
    expect(html).toMatch(/Entra em\s*2025\./);
  });

  it("no ano do pagamento avisa que não entra neste ano, e oculta o valor", () => {
    const data = { year: 2026, jcp_moved: MOVED } as Irpf;
    const html = renderToStaticMarkup(<JcpMovedNote data={data} hidden />);
    expect(html).toContain("não neste ano");
    expect(html).not.toContain("15,00");
  });
});

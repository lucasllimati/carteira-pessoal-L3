import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { AgendaItem } from "@/lib/agenda";

import { Grouped } from "./next-days-card";

const part = (id: string, date: string, what: string | null): AgendaItem => ({
  id,
  kind: "receivable",
  date,
  title: "Cobrar Ana",
  who: "Ana",
  what,
  amount: "10.00",
  currency: "BRL",
  estimated: false,
  incoming: true,
});
const render = (parts: AgendaItem[]) =>
  renderToStaticMarkup(
    <Grouped
      item={{ ...parts[0], amount: "20.00", overdue: false }}
      parts={parts}
      hidden={false}
    />,
  );

describe("Grouped", () => {
  it("no mesmo dia, a data aparece uma vez e cada cobrança diz do que é", () => {
    const html = render([part("1", "2099-01-05", "Mercado"), part("2", "2099-01-05", null)]);
    expect(html.match(/05\/01\/2099/g)).toHaveLength(1);
    expect(html).toContain("2 cobranças");
    expect(html).toContain("Mercado");
    expect(html).toContain("Cobrança 2");
  });
  it("em dias diferentes, cada uma mostra o seu", () => {
    const html = render([part("1", "2099-01-05", "A"), part("2", "2099-01-06", "B")]);
    expect(html).toContain("06/01/2099");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { PaceText } from "./objectives-view";

const followed = {
  current: "800.00",
  perMonth: "50.00",
  window: 3,
  limit: true,
  source: "",
};
const pace = { reached: false, missing: "200.00", perMonth: "50.00", month: "2027-04" };
const text = (over: object = {}, limit = true, until: string | null = null) =>
  renderToStaticMarkup(
    <PaceText pace={{ ...pace, ...over }} followed={{ ...followed, limit }} until={until} />,
  )
    .replace(/<[^>]+>/g, "")
    .replace(/\u00a0/g, " ");

describe("PaceText", () => {
  it("gasto acima do limite, caindo", () => {
    expect(text()).toContain("R$ 200,00 acima do limite.");
    expect(text()).toContain("cai R$ 50,00 por mês), chega em abril de 2027");
  });
  it("valor que cresce, contra o prazo", () => {
    expect(text({}, false, "2027-06")).toContain("Faltam R$ 200,00.");
    expect(text({}, false, "2027-06")).toContain("✓ Dentro do prazo");
    expect(text({}, false, "2027-01")).toContain("! Fora do prazo");
  });
  it("sem ritmo, sem data", () => {
    expect(text({ perMonth: "-5.00", month: null })).toContain("não cai: sem data");
    expect(text({ perMonth: "0.01", month: null }, false)).toContain("mais de 50 anos");
    expect(text({ perMonth: null, month: null }, false)).toContain("Ainda não há meses");
  });
  it("chegou", () => {
    expect(text({ reached: true })).toContain("Dentro do limite");
  });
});

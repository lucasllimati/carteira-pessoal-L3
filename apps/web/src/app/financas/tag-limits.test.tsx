import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TagLimit } from "@/lib/api";

import { LimitList, periodText, usedPct } from "./tag-limits";

const limit: TagLimit = {
  id: "1",
  tag: "Viagem",
  amount: "1000.00",
  starts_on: "2026-07-01",
  ends_on: "2026-07-31",
  spent: "800.00",
  left: "200.00",
  owed: [],
};
const html = (item: TagLimit, hidden = false) =>
  renderToStaticMarkup(
    <LimitList items={[item]} hidden={hidden} onEdit={() => {}} onRemove={async () => {}} />,
  );

describe("teto por etiqueta", () => {
  it("diz quanto sobra e o período", () => {
    const text = html(limit);
    expect(text).toContain("Sobram");
    expect(text).toContain("200,00");
    expect(text).toContain("de 01/07/2026 a 31/07/2026");
  });

  it("diz quanto passou, sem depender da cor", () => {
    const text = html({ ...limit, spent: "1300.00", left: "-300.00" });
    expect(text).toMatch(/Passou .*300,00 do teto/);
    expect(text).not.toContain("-R$");
  });

  it("escondido, nem a barra mostra a proporção", () => {
    const text = html(limit, true);
    expect(text).not.toContain("200,00");
    expect(text).not.toContain("width");
  });

  it("diz quem ainda deve", () => {
    const owed = [{ who: "Bia", amount: "35.00" }];
    expect(html(limit)).not.toContain("te devem");
    expect(html({ ...limit, owed })).toMatch(/Ainda te devem: Bia .*35,00/);
    expect(html({ ...limit, owed }, true)).not.toContain("35,00");
  });

  it("limita a barra e escreve prazos abertos", () => {
    expect(usedPct({ amount: "100.00", spent: "250.00" })).toBe(100);
    expect(periodText({ starts_on: null, ends_on: null })).toBe("sem prazo");
    expect(periodText({ starts_on: null, ends_on: "2026-07-31" })).toBe("até 31/07/2026");
  });
});

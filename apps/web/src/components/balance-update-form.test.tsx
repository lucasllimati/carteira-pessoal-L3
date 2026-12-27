import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { BalanceUpdate } from "@/lib/balance-update";

import { BalanceUpdateList } from "./balance-update-form";

const update: BalanceUpdate = {
  id: "a",
  name: "Tesouro Selic",
  value: "1200.00",
  day: "2026-12-24",
  source: "treasury",
  official: true,
  previous: "1000.00",
};
const noop = async () => {};

describe("conferir os saldos", () => {
  it("marca o publicado e deixa a estimativa para a pessoa", () => {
    const html = renderToStaticMarkup(
      <BalanceUpdateList
        ready={[update, { ...update, id: "b", name: "CDB", source: "curve", official: false }]}
        missing={["Cripto"]}
        quotes
        onSaved={noop}
      />,
    );
    expect(html.match(/checked=""/g)).toHaveLength(1);
    expect(html).toContain("Salvar 1 saldo");
    expect(html).toContain("estimativa pela taxa combinada");
    expect(html).toContain("Sem valor para sugerir: Cripto.");
  });

  it("sem nada a sugerir, não mostra o botão", () => {
    const html = renderToStaticMarkup(
      <BalanceUpdateList ready={[]} missing={["Cripto"]} quotes={false} onSaved={noop} />,
    );
    expect(html).not.toContain("<button");
    expect(html).toContain("cotações ligadas");
  });
});

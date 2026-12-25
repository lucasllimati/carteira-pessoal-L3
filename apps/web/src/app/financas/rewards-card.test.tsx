import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Reward } from "@/lib/api";

import { RewardLine } from "./rewards-card";

const reward: Reward = {
  id: "1",
  name: "Programa Teste",
  kind: "points",
  balance: "12000.00",
  expiring: "3000.00",
  expires_on: "2027-01-10",
  result_year: 2026,
  returned: "300.00",
  fee: "480.00",
};
const html = (hidden: boolean, item = reward) =>
  renderToStaticMarkup(
    <RewardLine reward={item} hidden={hidden} today="2026-12-25" onEdit={() => undefined} />,
  ).replace(/\u00a0/g, " ");

describe("linha do programa", () => {
  it("mostra o saldo, o que vence e o resultado do ano", () => {
    expect(html(false)).toContain("12.000 pontos");
    expect(html(false)).toContain("vence em 16 dias");
    expect(html(false)).toContain("custou R$ 180,00");
  });

  it("oculta os números e a edição", () => {
    expect(html(true)).not.toMatch(/12\.000|3\.000|180,00|Editar/);
  });

  it("sem validade nem ano, mostra só o saldo", () => {
    const only = { ...reward, expiring: null, expires_on: null, result_year: null };
    expect(html(false, { ...only, returned: null, fee: null })).not.toMatch(/vence|anuidade/);
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { MoodDay, PriceAlert, PriceChart } from "@/lib/api";
import type { Followed } from "@/lib/technicals";

import { AlertsCard } from "./alerts-card";
import { MoodPanel } from "./mood-card";
import { TechnicalCard } from "./technical-card";

vi.mock("@/components/confirm-dialog", () => ({ useConfirm: () => async () => true }));

const ASSET: Followed = {
  ticker: "PETR4",
  currency: "BRL",
  price: "33.00",
  dayChange: null,
  owned: true,
};
const ALERT: PriceAlert = {
  id: "a",
  ticker: "PETR4",
  currency: "BRL",
  direction: "down",
  price: "29.00",
  price_now: "28.50",
  reached_on: "2026-12-09",
};
const CHART: PriceChart = {
  ticker: "PETR4",
  currency: "BRL",
  restarted_on: null,
  points: ["30.00", "28.00", "33.00"].map((close, i) => ({
    date: `2026-12-0${i + 1}`,
    close,
    average_20: "30.00",
    average_50: null,
    average_200: null,
    lower: "27.00",
    upper: "33.00",
    rsi: "72.5",
  })),
  trades: [{ date: "2026-12-02", side: "buy", price: "28.10" }],
};
const text = (node: React.ReactNode) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");
const card = (chart: PriceChart, hidden = false) =>
  text(
    <TechnicalCard
      asset={ASSET}
      state={{ kind: "ready", data: chart }}
      reload={async () => undefined}
      days={365}
      onDays={() => undefined}
      alerts={[ALERT]}
      hidden={hidden}
    />,
  );

describe("gráfico e alertas", () => {
  it("mostra preço, média, alerta, compras e a leitura do IFR", () => {
    const shown = card(CHART);
    expect(shown).toContain("Último fechamento R$ 33,00");
    expect(shown).toContain("10% acima da média de 20 pregões (R$ 30,00)");
    expect(shown).toContain("72,5 de 100: subiu rápido");
    expect(shown).toMatch(/Média de 20.*Alerta.*Suas compras/);
    expect(shown).not.toContain("Banda de cima");
    expect(shown).toContain("não são recomendação");
  });

  it("oculto, não mostra a que preço a pessoa comprou", () => {
    expect(card(CHART, true)).not.toMatch(/Suas compras|28,10/);
  });

  it("avisa do possível desdobramento e da falta de preços", () => {
    expect(card({ ...CHART, restarted_on: "2026-12-01" })).toContain("O gráfico começa ali");
    expect(card({ ...CHART, points: [] })).toContain("não tem preços de PETR4");
  });

  it("diz qual alerta chegou e quando", () => {
    const shown = text(
      <AlertsCard asset={ASSET} alerts={[ALERT]} reload={async () => undefined} />,
    );
    expect(shown).toMatch(/cair até R\$ 29,00 · agora R\$ 28,50 Chegou em 09\/12\/2026/);
  });
});

describe("medo e ganância em cripto", () => {
  const panel = (data: MoodDay[]) =>
    text(<MoodPanel state={{ kind: "ready", data }} reload={async () => undefined} />);

  it("diz o índice de hoje, o de antes e a fonte", () => {
    const days: MoodDay[] = Array.from({ length: 31 }, (_, i) => ({
      date: `2026-12-${String(i + 1).padStart(2, "0")}`,
      value: i === 30 ? 19 : 60,
      mood: i === 30 ? "extreme_fear" : "greed",
    }));
    const page = panel(days);
    expect(page).toMatch(/19 Medo extremo em 31\/12\/2026/);
    expect(page).toMatch(/Há 7 dias 60 Ganância/);
    expect(page).toContain("Há 30 dias");
    expect(page).not.toContain("Há um ano");
    expect(page).toContain("alternative.me");
  });

  it("avisa quando a fonte não respondeu", () => {
    expect(panel([])).toContain("A fonte não respondeu agora.");
  });
});

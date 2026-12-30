import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { MonthsBody } from "./months-card";

const row = (ticker: string, gain: string) => ({
  ticker,
  asset_class: "acoes" as const,
  start: "100.00",
  end: "100.00",
  money_in: "0.00",
  income: "0.00",
  gain,
});
const html = (hidden: boolean) =>
  renderToStaticMarkup(
    <MonthsBody
      months={[
        { month: "2026-11", assets: [row("ITSA4", "-4.00")] },
        { month: "2026-12", assets: [row("ITSA4", "3.00"), row("PETR4", "7.00")] },
      ]}
      currency="BRL"
      hidden={hidden}
    />,
  );

it("mostra o melhor e o pior mês e o resumo do mês em curso, do maior ganho para o menor", () => {
  const text = html(false);
  expect(text).toMatch(/Melhor mês.*dezembro.*Pior mês.*novembro/);
  expect(text).toMatch(/PETR4.*ITSA4/);
});

it("com valores ocultos, não diz quais foram os meses bons nem quem puxou", () => {
  const text = html(true);
  expect(text).toMatch(/ITSA4.*PETR4/); // por nome, não pelo ganho
  expect(text).not.toMatch(/7,00|3,00|▲|▼/);
  expect(text).toContain("Gráfico escondido");
});

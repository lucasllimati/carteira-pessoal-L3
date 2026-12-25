import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IncomeOutlookMonth } from "@/lib/api";
import { formatMoney } from "@/lib/format";

import { OutlookCard } from "./outlook-card";

const month = (value: string, announced: string, expected: string): IncomeOutlookMonth => ({
  month: value,
  currency: "BRL",
  recorded: "0.00",
  estimated: "0.00",
  announced,
  expected,
});

const render = (outlook: IncomeOutlookMonth[], hidden = false) =>
  renderToStaticMarkup(
    <OutlookCard
      outlook={outlook}
      events={[]}
      announced={[]}
      currency="BRL"
      today="2026-12-25"
      hidden={hidden}
    />,
  );

describe("OutlookCard", () => {
  it("shows a range from what is confirmed to what repeats", () => {
    const html = render([month("2027-01", "40.00", "40.00"), month("2027-02", "0.00", "60.00")]);

    expect(html).toContain(`${formatMoney("40.00", "BRL")} a ${formatMoney("100.00", "BRL")}`);
  });

  it("shows one value when everything is already confirmed", () => {
    const html = render([month("2027-01", "40.00", "40.00")]);

    expect(html).not.toContain(`${formatMoney("40.00", "BRL")} a `);
  });

  it("hides both ends of the range", () => {
    const html = render([month("2027-01", "40.00", "90.00")], true);

    expect(html).not.toContain("40,00");
    expect(html).not.toContain("90,00");
  });
});

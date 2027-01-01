import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Receivable } from "@/lib/api";

import { RemindMany } from "./remind-many";

const item = (id: string, who: string) =>
  ({ id, who, amount: "10.00", currency: "BRL" }) as Receivable;
const show = (chosen: string[], hidden = false) =>
  renderToStaticMarkup(
    <RemindMany
      items={[item("a", "Ana"), item("b", "Caio"), item("c", "Ana")]}
      chosen={new Set(chosen)}
      busy={false}
      hidden={hidden}
      onChoose={() => undefined}
      onSave={() => undefined}
      onCancel={() => undefined}
    />,
  );

describe("RemindMany", () => {
  it("diz quantos estão marcados e a soma deles", () => {
    expect(show([])).toContain("Marque quem vai mudar de dia.");
    expect(show(["a", "c"])).toMatch(/2 marcados, R\$\s20,00/);
    expect(show(["a"], true)).not.toContain("10,00");
  });

  it("marca todos ou só os de uma pessoa, uma vez cada", () => {
    const html = show(["a", "b", "c"]);
    expect(html).toContain("Desmarcar todos");
    expect(html.match(/<option>Ana<\/option>/g)).toHaveLength(1);
  });
});

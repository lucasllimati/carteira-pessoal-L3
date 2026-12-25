import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Alert } from "@/lib/alerts";

import { ActionsCard } from "./actions-card";

const render = (alerts: Alert[]) =>
  renderToStaticMarkup(
    <ActionsCard
      alerts={alerts}
      positions={[]}
      classes={[]}
      watch={[]}
      currency="BRL"
      hidden={false}
      quotes={false}
      limits={{ asset: null, class: null }}
    />,
  );

describe("ActionsCard", () => {
  it("opens on the pending actions and counts them", () => {
    const html = render([{ kind: "class_targets", count: 1 }]);

    expect(html).toMatch(/aria-pressed="true"[^>]*>A fazer<span[^>]*>1</);
    expect(html).toContain("Definir pesos-alvo");
    expect(html.match(/<h2/g)).toHaveLength(1);
  });

  it("says that nothing is pending instead of showing an empty card", () => {
    expect(render([])).toContain("Nada pendente nos investimentos");
  });
});

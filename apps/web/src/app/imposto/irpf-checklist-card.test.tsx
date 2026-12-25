import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ChecklistItems } from "./irpf-checklist-card";

describe("o que falta para declarar", () => {
  it("diz o estado em texto, não só no símbolo, e leva ao lugar", () => {
    const html = renderToStaticMarkup(
      <ChecklistItems
        onTab={() => undefined}
        items={[
          { key: "bens", label: "Bens", detail: "2 prontos", state: "ready", href: "#bens" },
          { key: "darf", label: "DARF", detail: "1 guia", state: "check", tab: "monthly" },
        ]}
      />,
    );

    expect(html).toMatch(/Pronto: <\/span>2 prontos/);
    expect(html).toMatch(/Conferir: <\/span>1 guia/);
    expect(html).toContain('href="#bens"');
    expect(html).toContain('aria-label="Ver DARF"');
  });

  it("ano sem nada de bolsa", () => {
    expect(renderToStaticMarkup(<ChecklistItems items={[]} onTab={() => undefined} />)).toContain(
      "Nada da bolsa",
    );
  });
});

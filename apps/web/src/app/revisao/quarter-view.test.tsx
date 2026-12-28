import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Step } from "./quarter-view";

describe("passo da revisão do trimestre", () => {
  const html = (done: boolean) =>
    renderToStaticMarkup(
      <Step number={2} title="Quanto entrou e saiu" done={done} onToggle={() => undefined}>
        <p>Entrou R$ 10,00</p>
      </Step>,
    );

  it("tem título numerado e a marca ligada a ele", () => {
    expect(html(false)).toContain("2. Quanto entrou e saiu");
    expect(html(false)).toContain('aria-describedby="passo-2"');
    expect(html(false)).not.toContain("checked");
    expect(html(true)).toContain("checked");
  });

  it("no papel, a marca não aparece", () => {
    expect(html(true)).toMatch(/<label class="[^"]*print:hidden/);
  });
});

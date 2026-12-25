import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { StepsCard } from "./steps-card";

const STEPS = [
  { id: "a", title: "Trazer os investimentos", hint: "x", done: true },
  { id: "b", title: "Conferir as posições", hint: "compare", done: false },
];
const render = (steps: typeof STEPS | null) =>
  renderToStaticMarkup(<StepsCard steps={steps} action={null} onDismiss={() => undefined} />);

describe("StepsCard", () => {
  it("diz em uma linha quantos já foram e qual falta", () => {
    const html = render(STEPS);

    expect(html).toContain("Primeiros passos · 1 de 2");
    expect(html).toContain("falta conferir as posições");
  });

  it("carregando, guarda a altura que a linha vai ter", () => {
    expect(render(null)).toContain("min-h-13");
    expect(render(STEPS)).toContain("min-h-13");
  });

  it("com tudo feito, some", () => {
    expect(render(STEPS.map((step) => ({ ...step, done: true })))).toBe("");
  });
});

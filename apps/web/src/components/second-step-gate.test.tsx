import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { SecondStepGate } from "./second-step-gate";

vi.mock("./portfolio-provider", () => ({
  usePortfolio: () => ({ retry: async () => undefined, signOut: async () => undefined }),
}));
vi.mock("./use-resource", () => ({
  useResource: () => ({
    state: { kind: "ready", data: { enabled: false, recovery_codes_left: 0 } },
    reload: async () => undefined,
  }),
}));

describe("SecondStepGate", () => {
  it("explica o passo, deixa ligar a verificação e sair", () => {
    const html = renderToStaticMarkup(<SecondStepGate />);

    expect(html).toContain("Falta um passo para entrar");
    expect(html).toContain("Ligar a verificação em duas etapas");
    expect(html).toContain("Sair");
    expect(html.match(/<h1/g)).toHaveLength(1);
  });
});

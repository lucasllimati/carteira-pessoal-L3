import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveHideOnOpen, saveIdleMinutes } from "@/lib/privacy-prefs";

import { PrivacyCard } from "./privacy-card";

const mock = vi.hoisted(() => ({ session: { kind: "anonymous" } as unknown }));

vi.mock("@/components/portfolio-provider", () => ({
  usePortfolio: () => ({ session: mock.session }),
}));

const EMAIL = "ana@example.com";

function memoryStorage() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
    removeItem: (key: string) => void items.delete(key),
  };
}

describe("PrivacyCard", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", memoryStorage());
    vi.stubGlobal("sessionStorage", memoryStorage());
    mock.session = { kind: "signed-in", account: { email: EMAIL } };
  });
  afterEach(() => vi.unstubAllGlobals());

  it("sem sessão não mostra nada", () => {
    mock.session = { kind: "anonymous" };

    expect(renderToStaticMarkup(<PrivacyCard />)).toBe("");
  });

  it("começa desligado e diz que a sessão segue aberta", () => {
    const html = renderToStaticMarkup(<PrivacyCard />);

    expect(html).toContain("Abrir sempre com os valores ocultos");
    expect(html).not.toContain("checked");
    expect(html).toContain("Sair sozinho depois de ficar parado");
    expect(html).toContain(
      "A sessão continua aberta até você sair ou ela vencer (14 dias sem uso).",
    );
  });

  it("oferece as cinco escolhas de tempo, em português", () => {
    const html = renderToStaticMarkup(<PrivacyCard />);

    for (const label of ["Nunca", "5 minutos", "15 minutos", "30 minutos", "1 hora"]) {
      expect(html).toContain(`>${label}</option>`);
    }
  });

  it("mostra o que a pessoa salvou e o efeito do tempo", () => {
    saveHideOnOpen(EMAIL, true);
    saveIdleMinutes(EMAIL, 15);

    const html = renderToStaticMarkup(<PrivacyCard />);

    expect(html).toContain("checked");
    expect(html).toContain('<option value="15" selected="">15 minutos</option>');
    expect(html).toContain("a sessão é encerrada e pede a senha de novo");
  });

  it("a escolha de outra pessoa do mesmo navegador não aparece", () => {
    saveHideOnOpen("bia@example.com", true);
    saveIdleMinutes("bia@example.com", 5);

    const html = renderToStaticMarkup(<PrivacyCard />);

    expect(html).not.toContain("checked");
    expect(html).toContain('<option value="0" selected="">Nunca</option>');
  });
});

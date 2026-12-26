import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { snoozeKey } from "@/lib/security-notice";

import { SecurityNotice } from "./security-notice";

const mock = vi.hoisted(() => ({
  twoFactor: { kind: "loading" } as unknown,
  getTwoFactor: vi.fn(async () => ({ enabled: false })),
  requested: 0,
}));

vi.mock("@/components/use-resource", () => ({
  useResource: (load: unknown) => {
    // Quem consulta a API é só a faixa que vai aparecer: a escondida nem chega aqui.
    if (load === mock.getTwoFactor) mock.requested += 1;
    return { state: mock.twoFactor, reload: async () => undefined };
  },
}));

vi.mock("@/lib/api", () => ({ getTwoFactor: mock.getTwoFactor }));

const ready = (data: unknown) => ({ kind: "ready", data });
const EMAIL = "ana@example.com";
const render = () => renderToStaticMarkup(<SecurityNotice email={EMAIL} />);

function stubStorage(saved: string | null) {
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => (key === snoozeKey(EMAIL) ? saved : null),
    setItem: () => undefined,
  });
}

describe("SecurityNotice", () => {
  beforeEach(() => {
    mock.twoFactor = ready({ enabled: false, recovery_codes_left: 0 });
    mock.requested = 0;
    stubStorage(null);
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-23T12:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("sem a verificação em duas etapas, mostra a faixa com o caminho para Conta", () => {
    const html = render();

    expect(html).toContain("Proteja sua conta (2 min).");
    expect(html).toContain("Ligue a verificação em duas etapas");
    expect(html).toContain('href="/conta?aba=seguranca"');
    expect(html).toContain("Agora não");
  });

  it("com a resposta vinda da sessão, já nasce no lugar, sem consultar", () => {
    const show = (twoFactor: boolean) =>
      renderToStaticMarkup(<SecurityNotice email={EMAIL} twoFactor={twoFactor} />);

    expect(show(false)).toContain("Proteja sua conta (2 min).");
    expect(show(true)).toBe("");
    expect(mock.requested).toBe(0);
  });

  it("com a verificação em duas etapas ligada, não mostra nada", () => {
    mock.twoFactor = ready({ enabled: true, recovery_codes_left: 8 });

    expect(render()).toBe("");
  });

  it("enquanto carrega ou se a leitura falhar, não mostra nada", () => {
    mock.twoFactor = { kind: "loading" };
    expect(render()).toBe("");

    mock.twoFactor = { kind: "error", message: "Servidor fora do ar.", offline: true };
    expect(render()).toBe("");
  });

  it('depois de "Agora não" ela fica escondida e nem consulta a API', () => {
    stubStorage(new Date("2026-12-22T12:00:00Z").toISOString());

    expect(render()).toBe("");
    expect(mock.requested).toBe(0);
  });

  it("passados 7 dias, a faixa volta", () => {
    stubStorage(new Date("2026-12-15T12:00:00Z").toISOString());

    expect(render()).toContain("Proteja sua conta (2 min).");
  });

  it("com o armazenamento bloqueado, a faixa aparece", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("bloqueado");
      },
      setItem: () => undefined,
    });

    expect(render()).toContain("Proteja sua conta (2 min).");
  });
});

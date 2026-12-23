import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { BackupNotice } from "./backup-notice";

const mock = vi.hoisted(() => ({ state: { kind: "loading" } as unknown }));

vi.mock("@/components/use-resource", () => ({
  useResource: () => ({ state: mock.state, reload: async () => undefined }),
}));

function render(state: unknown): string {
  mock.state = state;
  return renderToStaticMarkup(<BackupNotice />);
}

describe("BackupNotice", () => {
  it("avisa sem mostrar o comando do administrador", () => {
    const html = render({
      kind: "ready",
      data: { configured: true, last_at: "2020-01-01T00:00:00Z" },
    });
    expect(html).toContain("Backup atrasado.");
    expect(html).toContain("Avise quem cuida do computador.");
    expect(html).not.toContain("carteira.admin");
    expect(html).not.toContain("<code");
  });

  it("não mostra nada sem pasta configurada, carregando ou com erro", () => {
    expect(render({ kind: "ready", data: { configured: false, last_at: null } })).toBe("");
    expect(render({ kind: "loading" })).toBe("");
    expect(render({ kind: "error", message: "falhou" })).toBe("");
  });
});

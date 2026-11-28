import { describe, expect, it } from "vitest";

import { syncMessage } from "./income-auto";

const base = { created: 0, already: 0, without_position: 0, ignored: 0, failed: [] as string[] };

describe("syncMessage", () => {
  it("conta o que entrou e o que já estava", () => {
    expect(syncMessage({ ...base, created: 3, already: 2 })).toBe(
      "3 proventos estimados adicionados. 2 já estavam na carteira.",
    );
  });

  it("singular e nada novo", () => {
    expect(syncMessage({ ...base, created: 1 })).toBe("1 provento estimado adicionado.");
    expect(syncMessage({ ...base, already: 1 })).toBe(
      "Nenhum provento novo. 1 já estava na carteira.",
    );
  });

  it("avisa os códigos que a B3 não devolveu", () => {
    expect(syncMessage({ ...base, failed: ["HGLG", "ITSA"] })).toBe(
      "Nenhum provento novo. Não consegui buscar HGLG e ITSA na B3 agora; tente mais tarde ou importe o Excel de Movimentação.",
    );
  });
});

import { describe, expect, it } from "vitest";

import { syncMessage } from "./income-auto";

const base = {
  created: 0,
  updated: 0,
  removed: 0,
  already: 0,
  without_position: 0,
  upcoming: 0,
  ignored: 0,
  failed: [] as string[],
};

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

  it("conta o que mudou e o que saiu", () => {
    expect(syncMessage({ ...base, updated: 1, removed: 2 })).toBe(
      "1 estimado atualizado pela quantidade na data com. 2 estimados removidos: o anúncio mudou, o valor real chegou ou não havia posição.",
    );
  });

  it("explica o que ficou de fora e o que ainda vem", () => {
    expect(syncMessage({ ...base, without_position: 2, upcoming: 1 })).toBe(
      "Nenhum provento novo. 2 anúncios ficaram de fora porque você não tinha o ativo na data com. 1 anúncio tem a data com ainda por vir: veja na agenda e busque de novo depois dela.",
    );
  });

  it("avisa os códigos que a B3 não devolveu", () => {
    expect(syncMessage({ ...base, failed: ["HGLG", "ITSA"] })).toBe(
      "Nenhum provento novo. A B3 não respondeu para HGLG e ITSA agora. Tente mais tarde ou importe o Excel de Movimentação.",
    );
  });
  it("com a B3 fora do ar, diz quantos em vez de listar todos", () => {
    const failed = ["AAAA", "BBBB", "CCCC", "DDDD", "EEEE", "FFFF"];
    expect(syncMessage({ ...base, failed })).toContain("A B3 não respondeu para 6 ativos agora.");
  });
  it("conta os proventos do extrato que ganharam a data com", () => {
    expect(syncMessage({ ...base, dated: 2 })).toBe(
      "Nenhum provento novo. 2 proventos do extrato ganharam a data com da B3: a conferência de quantidade passa a usar essa data.",
    );
  });
});

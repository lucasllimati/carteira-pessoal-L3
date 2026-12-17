import { describe, expect, it } from "vitest";

import { suggestionMessage } from "./profile-editor";

const result = {
  filled: 0,
  failed: [],
  companies_filled: 0,
  funds_filled: 0,
  funds_failed: [],
  known_filled: 0,
};

describe("mensagem do preenchimento automático", () => {
  it("soma o setor de todas as fontes e conta os fundos da CVM", () => {
    expect(
      suggestionMessage({
        ...result,
        filled: 2,
        companies_filled: 1,
        known_filled: 3,
        funds_filled: 1,
      }),
    ).toBe("6 ativos com setor e segmento. 1 fundo com gestora e administrador da CVM.");
  });

  it("diz quando não havia nada novo e quem não respondeu", () => {
    expect(suggestionMessage({ ...result, failed: ["ITSA4"], funds_failed: ["HGLG11"] })).toBe(
      "Nada novo para preencher. Sem resposta para ITSA4, HGLG11 agora.",
    );
  });
});

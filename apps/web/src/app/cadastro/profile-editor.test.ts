import { describe, expect, it } from "vitest";

import type { AssetProfile } from "@/lib/api";

import { draftInput, pendingDrafts, savedDraft } from "./profile-editor";

const ITEM: AssetProfile = {
  ticker: "ITSA4",
  asset_class: "acoes",
  currency: "BRL",
  sector: null,
  segment: null,
  manager: null,
  administrator: null,
  region: "nacional",
  region_auto: true,
  cnpj: "11222333000181",
  legal_name: null,
};

describe("rascunho do cadastro com CNPJ", () => {
  it("mostra o CNPJ salvo com a pontuação", () => {
    expect(savedDraft(ITEM).cnpj).toBe("11.222.333/0001-81");
  });

  it("o mesmo CNPJ com outra pontuação não conta como mudança", () => {
    const same = { ...savedDraft(ITEM), cnpj: " 11222333000181 " };
    const other = { ...savedDraft(ITEM), cnpj: "12.ABC.345/01DE-35" };

    expect(pendingDrafts([ITEM], { ITSA4: same })).toEqual([]);
    expect(pendingDrafts([ITEM], { ITSA4: other })).toHaveLength(1);
  });
});

describe("draftInput", () => {
  it("campo vazio apaga e região automática vai como null", () => {
    const draft = {
      ...savedDraft(ITEM),
      sector: "  Bancos ",
      segment: " ",
      category: " Tecnologia ",
    };

    expect(draftInput(draft)).toEqual({
      category: "Tecnologia",
      sector: "Bancos",
      segment: null,
      manager: null,
      administrator: null,
      cnpj: "11.222.333/0001-81",
      legal_name: null,
      region: null,
    });
    expect(draftInput({ ...draft, region: "internacional" }).region).toBe("internacional");
  });
});

import { describe, expect, it } from "vitest";

import { DELETE_CONFIRMATION, deleteConfirmationReady } from "./account";

describe("deleteConfirmationReady", () => {
  it("libera só com a senha e a palavra exata", () => {
    expect(deleteConfirmationReady("minha senha", DELETE_CONFIRMATION)).toBe(true);
  });

  it.each(["", "apagar", "APAGAR ", "SIM"])("recusa a confirmação %j", (typed) => {
    expect(deleteConfirmationReady("minha senha", typed)).toBe(false);
  });

  it("recusa sem senha", () => {
    expect(deleteConfirmationReady("", DELETE_CONFIRMATION)).toBe(false);
  });

  it("com a verificação em duas etapas ligada, pede também o código", () => {
    expect(deleteConfirmationReady("minha senha", DELETE_CONFIRMATION, { code: "" })).toBe(false);
    expect(deleteConfirmationReady("minha senha", DELETE_CONFIRMATION, { code: " " })).toBe(false);
    expect(deleteConfirmationReady("minha senha", DELETE_CONFIRMATION, { code: "123456" })).toBe(
      true,
    );
  });
});

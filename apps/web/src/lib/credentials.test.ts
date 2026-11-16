import { describe, expect, it } from "vitest";

import { credentialsError } from "./credentials";

describe("credentialsError", () => {
  it("aceita e-mail e senha válidos no cadastro", () => {
    expect(credentialsError("ana@example.com", "cavalo bateria grampo", "signup")).toBeNull();
  });

  it("recusa e-mail sem formato de e-mail", () => {
    expect(credentialsError("teste", "cavalo bateria grampo", "signup")).toMatch(/e-mail/i);
    expect(credentialsError("teste", "qualquer", "signin")).toMatch(/e-mail/i);
  });

  it("exige 12 caracteres na senha só no cadastro", () => {
    expect(credentialsError("ana@example.com", "12345", "signup")).toMatch(/12/);
    expect(credentialsError("ana@example.com", "12345", "signin")).toBeNull();
  });

  it("exige senha preenchida", () => {
    expect(credentialsError("ana@example.com", "", "signin")).toMatch(/senha/i);
  });
});

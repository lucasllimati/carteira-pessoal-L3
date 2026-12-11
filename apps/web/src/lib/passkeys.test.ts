import { describe, expect, it } from "vitest";

import {
  assertionToJson,
  base64urlToBytes,
  bytesToBase64url,
  creationOptionsFromJson,
  passkeyErrorMessage,
  requestOptionsFromJson,
} from "./passkeys";

describe("base64url", () => {
  it("ida e volta sem padding nem + /", () => {
    const bytes = new Uint8Array([251, 255, 191, 0, 1]);
    const text = bytesToBase64url(bytes);

    expect(text).toBe("-_-_AAE");
    expect(Array.from(base64urlToBytes(text))).toEqual(Array.from(bytes));
  });
});

describe("opções da API", () => {
  it("cadastro: desafio, id da pessoa e excluídas viram bytes", () => {
    const options = creationOptionsFromJson({
      challenge: "AQID",
      rp: { id: "localhost", name: "Carteira" },
      user: { id: "BAU", name: "ana@example.com", displayName: "ana@example.com" },
      pubKeyCredParams: [{ type: "public-key", alg: -7 }],
      excludeCredentials: [{ id: "Bwg", type: "public-key" }],
    });

    expect(Array.from(new Uint8Array(options.challenge as ArrayBuffer))).toEqual([1, 2, 3]);
    expect(Array.from(new Uint8Array(options.user.id as ArrayBuffer))).toEqual([4, 5]);
    expect(options.excludeCredentials?.[0]?.type).toBe("public-key");
    expect(options.rp.id).toBe("localhost");
  });

  it("login: sem lista de credenciais (o aparelho oferece as do site)", () => {
    const options = requestOptionsFromJson({ challenge: "AQID", userVerification: "required" });

    expect(options.allowCredentials).toBeUndefined();
    expect(options.userVerification).toBe("required");
  });
});

describe("resposta do aparelho", () => {
  it("assinatura vira JSON em base64url", () => {
    const buffer = (values: number[]) => new Uint8Array(values).buffer;
    const credential = {
      id: "AQ",
      rawId: buffer([1]),
      type: "public-key",
      authenticatorAttachment: "platform",
      getClientExtensionResults: () => ({}),
      response: {
        clientDataJSON: buffer([2]),
        authenticatorData: buffer([3]),
        signature: buffer([4]),
        userHandle: null,
      },
    } as unknown as PublicKeyCredential;

    expect(assertionToJson(credential)).toEqual({
      id: "AQ",
      rawId: "AQ",
      type: "public-key",
      authenticatorAttachment: "platform",
      clientExtensionResults: {},
      response: {
        clientDataJSON: "Ag",
        authenticatorData: "Aw",
        signature: "BA",
        userHandle: null,
      },
    });
  });
});

describe("mensagens", () => {
  it("cancelar não parece erro do sistema", () => {
    expect(passkeyErrorMessage(new DOMException("x", "NotAllowedError"))).toMatch(/cancelada/);
    expect(passkeyErrorMessage(new Error("Falhou"))).toBe("Falhou");
  });
});

import { describe, expect, it } from "vitest";

import { readAssetCode } from "./asset-page";

describe("readAssetCode", () => {
  it("normaliza o código", () => {
    expect(readAssetCode(" itsa4 ")).toBe("ITSA4");
    expect(readAssetCode("BRK.B")).toBe("BRK.B");
  });

  it("recusa vazio, longo ou com caracteres estranhos", () => {
    expect(readAssetCode(null)).toBeNull();
    expect(readAssetCode("")).toBeNull();
    expect(readAssetCode("ABCDEFGHIJKLM")).toBeNull();
    expect(readAssetCode("PETR4/../x")).toBeNull();
    expect(readAssetCode("<b>")).toBeNull();
    expect(readAssetCode("..")).toBeNull();
    expect(readAssetCode("-X")).toBeNull();
  });
});

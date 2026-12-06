import { describe, expect, it } from "vitest";

import { parseDecimalInput } from "./forms";

describe("parseDecimalInput: entradas estranhas", () => {
  it.each(["", " ", "1e21", "abc", "1,2,3", "--1", "1.2.3,4,5"])("recusa %j", (text) => {
    expect(parseDecimalInput(text, 2)).toBeNull();
  });

  it("recusa mais casas do que o campo aceita", () => {
    expect(parseDecimalInput("1,234", 2)).toBeNull();
  });
});

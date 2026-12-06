import { describe, expect, it } from "vitest";

import { GLOSSARY } from "./glossary";

describe("GLOSSARY", () => {
  it("não repete termo nem deixa explicação vazia", () => {
    const terms = GLOSSARY.map((item) => item.term);

    expect(new Set(terms).size).toBe(terms.length);
    expect(GLOSSARY.every((item) => item.meaning.length > 20)).toBe(true);
  });
});

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { MoneyInput, PercentInput, PriceInput, QuantityInput } from "./number-input";

const noop = () => {};

describe("campos numéricos", () => {
  it("mostra dinheiro com milhar e centavos", () => {
    expect(renderToStaticMarkup(<MoneyInput value="1500" onChange={noop} />)).toContain(
      'value="1.500,00"',
    );
  });

  it("mostra o preço com todas as casas informadas", () => {
    expect(renderToStaticMarkup(<PriceInput value="0,12345678" onChange={noop} />)).toContain(
      'value="0,12345678"',
    );
  });

  it("quantidade e percentual não ganham centavos", () => {
    expect(renderToStaticMarkup(<QuantityInput value="1500" onChange={noop} />)).toContain(
      'value="1.500"',
    );
    expect(renderToStaticMarkup(<PercentInput value="12,5" onChange={noop} />)).toContain(
      'value="12,5"',
    );
  });

  it("campo vazio continua vazio", () => {
    expect(renderToStaticMarkup(<MoneyInput value="" onChange={noop} />)).toContain('value=""');
  });
});

describe("todo campo decimal usa a máscara", () => {
  const root = join(__dirname, "..");
  const files = readdirSync(root, { recursive: true, encoding: "utf8" }).filter(
    (file) => file.endsWith(".tsx") && !file.includes(".test.") && !file.includes("number-input"),
  );

  it("nenhum arquivo monta o próprio campo decimal", () => {
    const loose = files.filter((file) =>
      /inputMode="decimal"/.test(readFileSync(join(root, file), "utf8")),
    );
    expect(loose).toEqual([]);
  });
});

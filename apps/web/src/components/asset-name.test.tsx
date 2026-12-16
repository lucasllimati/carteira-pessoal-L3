import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { AssetName } from "./asset-name";

it("mostra o nome, e nada sem cotação ou quando repete o código", () => {
  const html = (name?: string | null) =>
    renderToStaticMarkup(<AssetName name={name} ticker="WEGE3" />);
  expect(html("WEG")).toContain("WEG");
  expect(html(null)).toBe("");
  expect(html(undefined)).toBe("");
  expect(html("wege3")).toBe("");
});

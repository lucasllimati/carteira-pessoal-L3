import { describe, expect, it } from "vitest";

import type { AssetProfile } from "./api";

import { batchTargets } from "./profile-batch";

const item = (ticker: string, asset_class: string) => ({ ticker, asset_class }) as AssetProfile;
const ITEMS = [item("ITSA4", "acoes"), item("HGLG11", "fiis"), item("MXRF11", "fiis")];

describe("batchTargets", () => {
  it("takes only what was selected", () => {
    const found = batchTargets(ITEMS, new Set(["ITSA4", "HGLG11"]), "sector");

    expect(found.map((i) => i.ticker)).toEqual(["ITSA4", "HGLG11"]);
  });

  it("leaves shares out of the fund fields", () => {
    const found = batchTargets(ITEMS, new Set(["ITSA4", "HGLG11"]), "manager");

    expect(found.map((i) => i.ticker)).toEqual(["HGLG11"]);
  });
});

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import nextConfig from "../../next.config";

describe("api rewrites", () => {
  it("forwards every API resource the web client calls", async () => {
    const client = readFileSync(fileURLToPath(new URL("./api.ts", import.meta.url)), "utf8");
    const used = new Set(
      [...client.matchAll(/[`"]\/([a-z][a-z-]*)(?=[/?`"$])/g)].map((match) => match[1]),
    );
    used.delete("api"); // prefixo do próprio Next
    const rewrites = await nextConfig.rewrites!();
    const forwarded = new Set(
      (rewrites as { source: string }[]).map((rule) => rule.source.split("/")[2]),
    );

    expect(used.size).toBeGreaterThan(10);
    expect([...used].filter((resource) => !forwarded.has(resource))).toEqual([]);
  });
});

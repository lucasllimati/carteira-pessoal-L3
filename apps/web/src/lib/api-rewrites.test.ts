import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import nextConfig from "../../next.config";

describe("api rewrites", () => {
  it("forwards every API resource the web client calls", async () => {
    const folder = fileURLToPath(new URL("./api", import.meta.url));
    const client = readdirSync(folder)
      .filter((name) => name.endsWith(".ts") && !name.endsWith(".test.ts"))
      .map((name) => readFileSync(join(folder, name), "utf8"))
      .join("\n");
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

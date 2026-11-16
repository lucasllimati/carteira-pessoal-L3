import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

// Mesmo atalho do tsconfig (`@/` → `src/`), para testar componentes que o usam.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
});

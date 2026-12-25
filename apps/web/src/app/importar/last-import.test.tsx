import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ImportResult } from "@/lib/api";

import { LastImport } from "./import-view";

const RESULT: ImportResult = {
  import_id: "1",
  source: "template_csv",
  kind: "trades",
  file_name: "exemplo.csv",
  trades_read: 3,
  inserted: 3,
  duplicates: 0,
  already_imported: false,
  errors: [],
  rejected: [],
  breakdown: [],
  skipped: [],
  notes: [],
  excluded: 0,
  since: null,
  older: 0,
};

const text = (change: Partial<ImportResult>) =>
  renderToStaticMarkup(<LastImport result={{ ...RESULT, ...change }} />).replace(/<[^>]+>/g, "");

describe("resultado da importação com data de corte", () => {
  it("diz quantas linhas ficaram de fora e como incluir", () => {
    const html = text({ since: "2026-01-01", older: 2 });

    expect(html).toContain("2 linhas ficaram de fora por serem de antes de 01/01/2026.");
    expect(html).toContain("o que já entrou não duplica");
  });

  it("concorda no singular", () => {
    expect(text({ since: "2026-01-01", older: 1 })).toContain("1 linha ficou de fora por ser de");
  });

  it("no arquivo repetido não diz que ficaram de fora: podem já estar salvas", () => {
    const html = text({ since: "2026-01-01", older: 2, already_imported: true });

    expect(html).not.toContain("de fora");
    expect(html).toContain("não foram conferidas desta vez");
  });

  it("sem data, ou sem nada antes dela, não fala no assunto", () => {
    expect(text({})).not.toContain("de antes de");
    expect(text({ since: "2026-01-01" })).not.toContain("de antes de");
  });
});

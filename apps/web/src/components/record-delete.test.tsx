import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { RecordDelete } from "./record-delete";

describe("RecordDelete", () => {
  it("começa só com o botão, sem pedir confirmação", () => {
    const html = renderToStaticMarkup(
      <RecordDelete
        label="Excluir provento"
        question="Excluir o provento?"
        note="Não dá para desfazer."
        remove={async () => undefined}
        onDeleted={() => undefined}
      />,
    );
    expect(html).toContain("Excluir provento");
    expect(html).not.toContain("Sim, excluir");
    expect(html).not.toContain("Excluir o provento?");
    expect(html).toContain('role="alert"');
  });
});

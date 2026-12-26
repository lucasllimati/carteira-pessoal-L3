import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { TableDownload } from "./table-download";

const render = (rows: string[], hidden = false) =>
  renderToStaticMarkup(
    <TableDownload
      screen="teste"
      what="o teste"
      columns={[{ label: "Nome", of: (row: string) => row }]}
      rows={rows}
      hidden={hidden}
    />,
  );

describe("TableDownload", () => {
  it("some sem linhas e desliga com os valores ocultos", () => {
    expect(render([])).toBe("");
    expect(render(["a"])).not.toContain("disabled=");
    expect(render(["a"], true)).toContain("disabled=");
  });
});

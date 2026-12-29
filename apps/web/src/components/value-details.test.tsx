import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { detailsPosition, ValueDetails } from "./value-details";

it("abre embaixo, ou acima quando falta espaço, sempre dentro da tela", () => {
  const screen = { width: 1000, height: 800 };
  expect(detailsPosition({ right: 900, top: 80, bottom: 100 }, screen)).toEqual({
    left: 532,
    width: 368,
    maxHeight: 692,
    top: 100,
  });
  expect(detailsPosition({ right: 900, top: 700, bottom: 720 }, screen)).toMatchObject({
    bottom: 100,
    maxHeight: 692,
  });
  expect(
    detailsPosition({ right: 100, top: 80, bottom: 100 }, { width: 320, height: 640 }),
  ).toMatchObject({ left: 8, width: 304 });
});

it("fechada, mostra só o valor e diz o que abre", () => {
  const html = renderToStaticMarkup(
    <ValueDetails label="a conta de ITSA4" value="R$ 10,00">
      segredo
    </ValueDetails>,
  );
  expect(html).toContain("ver a conta de ITSA4");
  expect(html).toContain('aria-expanded="false"');
  expect(html).not.toContain("segredo");
});

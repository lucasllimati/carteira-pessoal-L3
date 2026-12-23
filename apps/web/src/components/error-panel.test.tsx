import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ErrorPanel } from "./error-panel";

describe("ErrorPanel", () => {
  it("explica, oferece tentar de novo e voltar à visão geral", () => {
    const html = renderToStaticMarkup(<ErrorPanel reference={null} onRetry={() => {}} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain("Esta tela deu erro");
    expect(html).toContain("Seus dados continuam salvos");
    expect(html).toContain("Tentar de novo");
    expect(html).toMatch(/<a [^>]*href="\/"[^>]*>Abrir a visão geral<\/a>/);
  });

  it("mostra a referência quando há uma e não mostra o rótulo quando não há", () => {
    const withRef = renderToStaticMarkup(<ErrorPanel reference="abc-123" onRetry={() => {}} />);
    expect(withRef).toContain("abc-123");
    expect(withRef).toContain("Referência para quem cuida do servidor");
    const without = renderToStaticMarkup(<ErrorPanel reference={null} onRetry={() => {}} />);
    expect(without).not.toContain("Referência");
  });

  it("tem um único título e o botão é do tipo button", () => {
    const html = renderToStaticMarkup(<ErrorPanel reference={null} onRetry={() => {}} />);
    expect(html.match(/<h1/g)).toHaveLength(1);
    expect(html).toContain('type="button"');
  });
});

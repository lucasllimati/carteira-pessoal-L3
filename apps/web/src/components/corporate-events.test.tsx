import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { CorporateEventItem } from "@/lib/api";

import { ConfirmProvider } from "./confirm-dialog";
import { EventsSection } from "./corporate-events";

const mock = vi.hoisted(() => ({ state: { kind: "loading" } as unknown }));

vi.mock("./use-resource", () => ({
  useResource: () => ({ state: mock.state, reload: async () => undefined }),
}));

function event(overrides: Partial<CorporateEventItem> = {}): CorporateEventItem {
  return {
    id: "e1",
    event_date: "2025-05-29",
    ticker: "BBAS3",
    kind: "subscription",
    quantity: "166",
    currency: "BRL",
    unit_cost: null,
    cost_pending: true,
    manual: false,
    import_file_name: "movimentacao.xlsx",
    created_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

function render(events: CorporateEventItem[]): string {
  mock.state = { kind: "ready", data: events };
  return renderToStaticMarkup(
    <ConfirmProvider>
      <EventsSection hidden={false} onChanged={async () => undefined} />
    </ConfirmProvider>,
  );
}

describe("EventsSection", () => {
  it("mostra a amortização com as cotas e a devolução por cota, sem pedir custo", () => {
    const html = render([
      event({ kind: "amortization", ticker: "HGLG11", unit_cost: "8.50", cost_pending: false }),
    ]);

    expect(html).toContain("Amortização de fundo");
    expect(html).toContain("166 cotas");
    expect(html).toMatch(/8,50 por cota/);
    expect(html).not.toContain("Informar custo");
  });

  it("oferece excluir em todo evento, importado ou lançado à mão", () => {
    const html = render([
      event(),
      event({ id: "e2", kind: "bonus", ticker: "ITSA4", manual: true, import_file_name: null }),
    ]);

    expect(html).toContain('aria-label="Excluir subscrição de BBAS3 em 29/05/2025"');
    expect(html).toContain('aria-label="Excluir bonificação de ITSA4 em 29/05/2025"');
    expect(html).toContain("extrato da B3");
    expect(html).toContain("lançado à mão");
  });

  it("oferece editar em todo evento, com o nome acessível por tipo, ativo e data", () => {
    const html = render([
      event(),
      event({ id: "e2", kind: "bonus", ticker: "ITSA4", manual: true, import_file_name: null }),
    ]);

    expect(html).toContain('aria-label="Editar subscrição de BBAS3 em 29/05/2025"');
    expect(html).toContain('aria-label="Editar bonificação de ITSA4 em 29/05/2025"');
  });

  it("dois eventos do mesmo tipo e ativo em datas diferentes têm nomes diferentes", () => {
    const html = render([
      event({ id: "e1", event_date: "2025-05-29" }),
      event({ id: "e2", event_date: "2025-08-13" }),
    ]);

    expect(html).toContain('aria-label="Excluir subscrição de BBAS3 em 29/05/2025"');
    expect(html).toContain('aria-label="Excluir subscrição de BBAS3 em 13/08/2025"');
  });

  it("sem eventos, mostra o vazio e nenhum botão de excluir", () => {
    const html = render([]);

    expect(html).toContain("Nenhum evento.");
    expect(html).not.toContain("Excluir");
    expect(html).not.toContain("Editar subscrição");
  });
});

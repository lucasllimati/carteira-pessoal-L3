import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { EventSearch as Result, MissingEvent } from "@/lib/api";
import { eventKey, newDraft } from "@/lib/event-search";

import { EventResults, EventSearch } from "./event-search";

const bonus: MissingEvent = {
  ticker: "ITSA4",
  ex_date: "2024-12-03",
  kind: "bonus",
  sure: false,
  currency: "BRL",
  held: "73",
  quantity: "3",
  exact: "3.65",
  unit_cost: null,
  notice_url: null,
};

function html(items: MissingEvent[], extra: Partial<Result> = {}, hidden = false): string {
  const drafts = Object.fromEntries(items.map((item) => [eventKey(item), newDraft(item)]));
  return renderToStaticMarkup(
    <EventResults
      result={{ items, failed: [], skipped: [], official: true, costs: [], offers: [], ...extra }}
      drafts={drafts}
      costs={{}}
      hidden={hidden}
      chosen={items.length}
      onChange={vi.fn()}
      onCost={vi.fn()}
      onSave={vi.fn()}
    />,
  );
}

describe("busca de eventos", () => {
  it("só busca pelo clique e diz o que envia", () => {
    const page = renderToStaticMarkup(<EventSearch hidden={false} onSaved={async () => {}} />);
    expect(page).toContain("Buscar eventos");
    expect(page).toContain("só os códigos dos ativos");
    expect(page).not.toContain("<form");
  });

  it("tipo estimado pode ser trocado; o da B3, não", () => {
    expect(html([bonus])).toContain("Tipo de ITSA4 em 03/12/2024");
    expect(html([{ ...bonus, sure: true }])).not.toContain("<select");
    expect(html([{ ...bonus, sure: true }])).not.toContain("estimado pela proporção");
    // Em dólar não existe bonificação para escolher.
    const abroad = html([{ ...bonus, ticker: "AAPL", currency: "USD", kind: "split" }]);
    expect(abroad).not.toContain("<select");
    expect(abroad).not.toContain("estimado pela proporção");
  });

  it("grupamento pede a quantidade nova e não tem valor por ação", () => {
    const page = html([{ ...bonus, kind: "reverse_split" }]);
    expect(page).toContain("Quantidade nova");
    expect(page).not.toContain("Valor por ação");
  });

  it("conta os escolhidos e avisa quando nada falta", () => {
    expect(html([bonus])).toContain("Confirmar 1 evento<");
    expect(html([bonus, { ...bonus, ex_date: "2025-12-19" }])).toContain("Confirmar 2 eventos");
    const empty = html([], { failed: ["KLBN4"] });
    expect(empty).toContain("Nada para confirmar no que deu para conferir.");
    expect(empty).toContain("Sem o histórico de KLBN4");
  });

  it("com valores ocultos, a posição e a quantidade não aparecem", () => {
    const page = html([bonus], {}, true);
    expect(page).toContain('type="password"');
    expect(page).not.toContain("73");
    expect(page).not.toContain("3,65");
  });

  it("o preço oficial vem preenchido e editável; sem ele, o link do comunicado", () => {
    const priced = html([{ ...bonus, sure: true, unit_cost: "4.12816527" }]);
    expect(priced).toContain('value="4,12816527"');
    expect(priced).toContain("formulário da empresa na CVM");
    const filed = html([{ ...bonus, sure: true, notice_url: "https://www.rad.cvm.gov.br/x" }]);
    expect(filed).toContain('href="https://www.rad.cvm.gov.br/x"');
    expect(filed).toContain('rel="noopener noreferrer"');
  });

  it("custo que falta num evento já lançado e subscrição aberta", () => {
    const page = html([], {
      costs: [
        {
          event_id: "e1",
          event_date: "2025-05-02",
          ticker: "HGLG11",
          kind: "subscription",
          quantity: "10",
          unit_cost: "166.5",
          notice_url: null,
        },
      ],
      offers: [
        {
          ticker: "XPML11",
          com_date: "2026-09-17",
          last_day: "2026-10-02",
          price: "110.93",
          percentage: "5.6",
          held: "100",
          rights: "5",
          total: "554.65",
        },
      ],
    });
    expect(page).toContain('value="166,50"');
    expect(page).toContain("publicado pela B3");
    expect(page).toMatch(/XPML11 a R\$\s110,93, até/);
    expect(page).toContain("não é");
  });
});

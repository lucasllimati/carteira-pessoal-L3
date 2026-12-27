import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "@/lib/api";

import { AssetIssues } from "./asset-issues";

function mismatch(day: string, id: string, exDate: string | null): PortfolioIssue {
  return {
    kind: "income_quantity_mismatch",
    ticker: "AESB3",
    income_id: id,
    pay_date: day,
    ex_date: exDate,
    quantity: "411",
    held: "462",
    fingerprint: `income_quantity_mismatch|AESB3|${day}`,
  } as PortfolioIssue;
}

const oversold = {
  kind: "sale_shortfall",
  ticker: "QQQQ",
  trade_id: "t1",
  trade_date: "2025-03-14",
  currency: "USD",
  quantity: "7.5",
  held: "5.25",
  fingerprint: null,
} as PortfolioIssue;

function render(items: PortfolioIssue[], hidden = false, ticker = "AESB3") {
  return renderToStaticMarkup(
    <AssetIssues
      ticker={ticker}
      items={items}
      pricesChecked
      hidden={hidden}
      onShow={() => undefined}
      onFixed={async () => undefined}
    />,
  );
}

describe("AssetIssues: provento que não bate", () => {
  it("com um pagamento sem data com, deixa informar a data e lançar a venda que falta", () => {
    const html = render([mismatch("2022-09-30", "i1", null)]);
    expect(html).toContain("Informar a data com");
    expect(html).toContain("Lançar a venda que falta");
    expect(html).toContain("Está certo");
  });

  it("com vários pagamentos, não pede uma data só (cada um tem a sua)", () => {
    const html = render([mismatch("2022-09-30", "i1", null), mismatch("2022-10-31", "i2", null)]);
    expect(html).not.toContain("Informar a data com");
    expect(html).toContain("Lançar a venda que falta");
  });

  it("com um pagamento, oferece editar o lançamento (não só a data com)", () => {
    const html = render([mismatch("2022-09-30", "i1", null)]);
    expect(html).toContain("Editar o pagamento");
    expect(html).not.toContain("Editar um pagamento por vez");
  });

  it("com vários pagamentos, deixa editar cada um, sem mandar para outra tela", () => {
    const html = render([mismatch("2022-09-30", "i1", null), mismatch("2022-10-31", "i2", null)]);
    expect(html).toContain("Editar um pagamento por vez");
    expect(html).toContain("30/09/2022");
    expect(html).toContain("31/10/2022");
    expect(html).not.toContain("/proventos");
  });

  it("dividendo e JCP pagos no mesmo dia dividem a data com: um formulário para os dois", () => {
    // TAEE4: o extrato pagou 50 em 27/11/2024 porque a data com foi antes de uma compra.
    const html = render([mismatch("2024-11-27", "i1", null), mismatch("2024-11-27", "i2", null)]);
    expect(html).toContain("Informar a data com");
    expect(html).toContain("Vale para os 2 pagamentos de 27/11/2024");
    expect(html).toContain("Editar um pagamento por vez");
  });

  it("com a data com já guardada, não mostra o formulário", () => {
    const html = render([mismatch("2022-09-30", "i1", "2022-09-20")]);
    expect(html).not.toContain("Informar a data com");
  });

  it("num recibo de subscrição, manda reenviar o extrato e não oferece lançar a compra", () => {
    // O recibo (KNRI13) vem do extrato de Movimentação, não do ledger: uma compra lançada
    // não mudaria a quantidade conferida e poria o recibo no preço médio e no imposto.
    const paidForOne = { ...mismatch("2022-09-30", "i1", null), quantity: "1", held: "0" };
    const html = render([paidForOne], false, "KNRI13");
    expect(html).toContain("Enviar o extrato de novo");
    expect(html).toContain("/importar");
    expect(html).not.toContain("Lançar a compra que falta");
    expect(html).not.toContain("Lançar a venda que falta");
    expect(html).toContain("Está certo");
  });

  it("com os valores ocultos, não mostra o formulário", () => {
    expect(render([mismatch("2022-09-30", "i1", null)], true)).not.toContain("Informar a data com");
  });

  it("quantidade a menos também pode ser evento que o extrato não trouxe; a mais, não", () => {
    const missing = { ...mismatch("2022-09-30", "i1", null), quantity: "105", held: "100" };
    expect(render([missing])).toContain("Buscar evento que falta");
    expect(render([mismatch("2022-09-30", "i1", null)])).not.toContain("Buscar evento que falta");
    expect(render([missing], false, "KNRI13")).not.toContain("Buscar evento que falta");
  });
});

describe("AssetIssues: venda maior que a posição", () => {
  it("explica a diferença e oferece lançar a compra que falta ou ver a venda", () => {
    const html = render([oversold], false, "QQQQ");
    expect(html).toContain("Venda maior que a posição. As linhas do histórico");
    expect(html).toContain("Lançar a compra que falta");
    expect(html).toContain("Ver no histórico");
    // Pode ser uma bonificação que o extrato não trouxe (ADR 0031).
    expect(html).toContain("Buscar evento que falta");
  });

  it("não dá para marcar como certo: a conta só fecha corrigindo", () => {
    expect(render([oversold], false, "QQQQ")).not.toContain("Está certo:");
  });

  it("com os valores ocultos, sem as quantidades", () => {
    expect(render([oversold], true, "QQQQ")).not.toMatch(/7,5|5,25/);
  });
});

describe("AssetIssues: saiu e voltou", () => {
  const loan = {
    kind: "round_trip",
    ticker: "PETR4",
    trade_id: "t1",
    other_id: "t2",
    trade_date: "2026-02-10",
    back_on: "2026-03-20",
    price: "35",
    currency: "BRL",
    quantity: "50",
    fingerprint: "round_trip|PETR4",
  } as PortfolioIssue;

  it("mostra as duas datas e deixa a pessoa dizer o que foi", () => {
    const html = render([loan], false, "PETR4");
    expect(html).toContain("foi empréstimo?");
    expect(html).toContain("10/02/2026");
    expect(html).toContain("20/03/2026");
    expect(html).toContain("É empréstimo: tirar os dois");
    expect(html).toContain("Foi venda e compra mesmo");
  });

  it("com os valores ocultos, não mostra quantidade nem preço", () => {
    const html = render([loan], true, "PETR4");
    expect(html).not.toMatch(/35,00|de 50 /);
  });
});

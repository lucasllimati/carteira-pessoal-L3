import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Checklist } from "@/app/fechamento/close-checklist-card";
import { WaitingRow } from "@/app/renda-fixa/matured-card";
import type { FinanceTransaction, Holding, PlanItem } from "@/lib/api";

import { ClassPlanList } from "./class-plan";
import { PendingBadge } from "./pending-attention";
import { SalaryNotice } from "./salary-card";

const nothing = () => {};
const holding = {
  id: "h",
  name: "CDB Exemplo",
  currency: "BRL",
  current_value: "1000.00",
  maturity_date: "2026-12-18",
} as Holding & { maturity_date: string };
const credit = {
  id: "t",
  amount: "1080.00",
  posted_on: "2026-12-18",
  description: "RESGATE CDB",
} as FinanceTransaction;
const row = (extra: Partial<Parameters<typeof WaitingRow>[0]>) =>
  renderToStaticMarkup(
    <WaitingRow
      holding={holding}
      credit={credit}
      searching={false}
      hidden={false}
      busy={false}
      onRedeem={nothing}
      onOpen={nothing}
      {...extra}
    />,
  );

describe("cartões que avisam sozinhos", () => {
  it("o selo do menu mostra o número e o diz por extenso; zero ou lendo, nada", () => {
    expect(renderToStaticMarkup(<PendingBadge total={3} />)).toContain("3 pendências");
    expect(renderToStaticMarkup(<PendingBadge total={0} />)).toBe("");
    expect(renderToStaticMarkup(<PendingBadge total={null} fallback="x" />)).toBe("x");
  });

  it("o que venceu mostra a entrada achada e pede a confirmação", () => {
    const html = row({});
    expect(html).toContain("1.080,00");
    expect(html).toContain("É este, encerrar");
    expect(row({ credit: null })).toContain("Nenhuma entrada parecida");
  });

  it("com os valores ocultos não dá para confirmar às cegas", () => {
    const html = row({ hidden: true });
    expect(html).not.toContain("1.080,00");
    expect(html).not.toContain("É este, encerrar");
  });

  it("o salário diz o que falta e avisa quando o saldo vai acabar", () => {
    const props = { income: "5000.00", missing: "700.00", hidden: false, quotes: false };
    const html = renderToStaticMarkup(<SalaryNotice {...props} shortOn="2026-12-30" />);
    expect(html).toContain("700,00");
    expect(html).toContain("o saldo acaba em 30/12/2026");
    expect(html).not.toContain("saíram");
    expect(renderToStaticMarkup(<SalaryNotice {...props} shortOn={null} out="400.00" />)).toContain(
      "400,00 que saíram dos investimentos",
    );
    expect(renderToStaticMarkup(<SalaryNotice {...props} shortOn={null} hidden />)).not.toContain(
      "700,00",
    );
  });

  it("a divisão esconde a classe que não recebe nada; sem metas, convida a definir", () => {
    const item = (asset_class: PlanItem["asset_class"], amount: string) =>
      ({
        asset_class,
        amount,
        after_pct: "10.00",
        target_pct: "20.00",
        tickers: [],
        has_ticker_targets: false,
      }) as unknown as PlanItem;
    const html = renderToStaticMarkup(
      <ClassPlanList
        items={[item("fiis", "700.00"), item("renda_fixa", "0.00")]}
        hidden={false}
        quotes={false}
      />,
    );
    expect(html.match(/<li/g)).toHaveLength(1);
    expect(
      renderToStaticMarkup(<ClassPlanList items={[]} hidden={false} quotes={false} />),
    ).toContain("Definir as metas");
  });

  it("a lista do fechamento separa o que falta do que está certo", () => {
    const line = (id: string, done: boolean) => ({ id, text: id, done, href: "/x", action: "Ver" });
    const html = renderToStaticMarkup(
      <Checklist items={[line("saldos", false), line("extratos", true)]} />,
    );
    expect(html).toContain("1 ponto antes");
    expect(html).toContain("Certo: extratos.");
    expect(renderToStaticMarkup(<Checklist items={[line("a", true)]} />)).toContain(
      "Tudo conferido",
    );
    expect(renderToStaticMarkup(<Checklist items={[]} />)).toBe("");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FinanceTransaction, FolderGroup } from "@/lib/api";

import { FolderGroups } from "./receipts-folder";

const entry = (id: string) =>
  ({
    id,
    description: "CONSULTA QA",
    title: null,
    posted_on: "2026-11-10",
    amount: "-300.00",
    currency: "BRL",
  }) as unknown as FinanceTransaction;
const group = (...receipts: number[]): FolderGroup => ({
  name: "Saúde",
  entries: receipts.map((n, index) => ({ entry: entry(String(index)), receipts: n })),
});
const html = (groups: FolderGroup[], hidden = false) =>
  renderToStaticMarkup(
    <FolderGroups groups={groups} year={2026} hidden={hidden} busy={false} onDownload={() => {}} />,
  );

describe("comprovantes do ano", () => {
  it("diz quantos faltam e deixa baixar os que existem", () => {
    const text = html([group(1, 0)]);
    for (const part of ["Sem comprovante: 1 de 2 gastos", "falta o comprovante", "Baixar tudo"]) {
      expect(text).toContain(part);
    }
  });

  it("sem nenhum comprovante não há o que baixar; completo, avisa", () => {
    expect(html([group(0)])).not.toContain("Baixar tudo");
    expect(html([group(2)])).toContain("Todos têm comprovante");
    expect(html([])).toContain("Nenhum gasto desses em 2026");
  });

  it("esconde os valores", () => {
    expect(html([group(1)], true)).not.toContain("300,00");
  });
});

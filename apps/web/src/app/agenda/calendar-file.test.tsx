import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { AgendaItem } from "@/lib/agenda";

import { CalendarFile } from "./calendar-file";

const item = (kind: AgendaItem["kind"], id: string): AgendaItem => ({
  id,
  kind,
  date: "2026-12-24",
  title: id,
  amount: "10.00",
  currency: "BRL",
  estimated: false,
});

/** O `<input>` da caixa com esse nome, como texto. */
function box(html: string, label: string): string {
  const found = new RegExp(`<input[^>]*>(?=\\s*${label}<)`).exec(html);
  expect(found, `caixa "${label}"`).not.toBeNull();
  return found![0];
}

describe("CalendarFile", () => {
  const html = renderToStaticMarkup(
    <CalendarFile items={[item("darf", "darf-1"), item("recurring", "recurring-1")]} />,
  );

  it("oferece os recorrentes como uma escolha, desmarcada por padrão", () => {
    expect(box(html, "Recorrentes")).not.toContain("checked");
    expect(box(html, "DARF")).toContain("checked");
  });

  it("só conta os tipos marcados (os recorrentes ficam de fora até a pessoa marcar)", () => {
    expect(html).toContain("Baixar 1 compromisso");
  });

  it("diz que o recorrente que sai também avisa na véspera", () => {
    expect(html).toContain("recorrente que sai avisam na véspera");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { Notice, Notices } from "@/lib/api";

import { NoticeBoard } from "./notices-view";

const item = (patch: Partial<Notice>): Notice => ({
  key: "ipe-1",
  tickers: ["ABCD3"],
  code: "ABCD",
  watched: false,
  day: "2026-12-20",
  kind: "relevant",
  title: "Aquisição de empresa",
  url: "https://www.rad.cvm.gov.br/x",
  event_day: null,
  status: null,
  ...patch,
});
const html = (items: Notice[], patch: Partial<Notices> = {}) =>
  renderToStaticMarkup(
    <NoticeBoard
      data={{ available: true, published_until: "2026-12-24", items, ...patch }}
      today="2027-01-01"
      busy={false}
      error={null}
      mark={async () => undefined}
    />,
  );
const text = (markup: string) => markup.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

it("mostra os novos com o link oficial em outra aba e as três ações", () => {
  const markup = html([item({}), item({ key: "ipe-2", title: "Já lido", status: "seen" })]);
  expect(markup).toContain('href="https://www.rad.cvm.gov.br/x" target="_blank" rel="noopener');
  expect(text(markup)).toMatch(/Aquisição de empresa.*Já vi.*Ver depois.*Dispensar/);
  expect(text(markup)).not.toContain("Já lido");
  expect(text(markup)).toContain("publicados até 24/12/2026");
});

it("destaca a assembleia que vem aí", () => {
  const shown = text(
    html([item({ kind: "meeting", title: "Edital (AGE): mudança", event_day: "2027-01-20" })]),
  );
  expect(shown).toMatch(/Próximas assembleias.*20\/01\/2027.*ABCD3.*Edital \(AGE\)/);
});

it("avisa quando a CVM não respondeu", () => {
  expect(text(html([], { available: false, published_until: null }))).toContain(
    "A CVM não respondeu agora",
  );
});

import { describe, expect, it } from "vitest";

import type { Notice } from "@/lib/api";

import { filterNotices, nextMeetings, noticeAsset, type NoticeFilter } from "./notices";

export const notice = (patch: Partial<Notice>): Notice => ({
  key: "ipe-1",
  tickers: ["ABCD3"],
  code: "ABCD",
  watched: false,
  day: "2026-12-20",
  kind: "relevant",
  title: "Aquisição",
  url: "https://www.rad.cvm.gov.br/x",
  event_day: null,
  status: null,
  ...patch,
});
const TODAY = "2027-01-01";
const all: NoticeFilter = { shelf: "new", days: 30, asset: null, kind: null };
const keys = (items: Notice[]) => items.map((item) => item.key);

describe("filterNotices", () => {
  const items = [
    notice({ key: "novo" }),
    notice({ key: "antigo", day: "2026-10-01" }),
    notice({ key: "visto", day: "2026-08-01", status: "seen" }),
    notice({ key: "fundo", tickers: ["FNDO11"], code: "FNDO", kind: "report" }),
  ];

  it("separa por marca; o período só vale para os novos", () => {
    expect(keys(filterNotices(items, all, TODAY))).toEqual(["novo", "fundo"]);
    expect(keys(filterNotices(items, { ...all, days: 180 }, TODAY))).toHaveLength(3);
    expect(keys(filterNotices(items, { ...all, shelf: "seen" }, TODAY))).toEqual(["visto"]);
  });

  it("filtra por ativo e por tipo", () => {
    expect(keys(filterNotices(items, { ...all, asset: "FNDO11" }, TODAY))).toEqual(["fundo"]);
    expect(keys(filterNotices(items, { ...all, kind: "relevant" }, TODAY))).toEqual(["novo"]);
  });
});

it("junta os documentos da mesma assembleia e deixa de fora as que já passaram", () => {
  const meetings = nextMeetings(
    [
      notice({ key: "a", event_day: "2027-02-10" }),
      notice({ key: "b", event_day: "2027-01-05", tickers: ["FNDO11"] }),
      notice({ key: "c", event_day: "2027-02-10" }),
      notice({ key: "d", event_day: "2026-12-30" }),
      notice({ key: "e", event_day: "2027-01-05", tickers: [] }),
    ],
    TODAY,
  );
  expect(meetings.map((m) => [m.asset, m.day, m.notices.length])).toEqual([
    ["FNDO11", "2027-01-05", 1],
    ["ABCD3", "2027-02-10", 2],
  ]);
});

it("mostra os códigos da pessoa ou, já vendido, as quatro letras", () => {
  expect(noticeAsset(notice({ tickers: ["ABCD3", "ABCD4"] }))).toBe("ABCD3 e ABCD4");
  expect(noticeAsset(notice({ tickers: [] }))).toBe("ABCD");
});

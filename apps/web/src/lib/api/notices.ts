/** Comunicados oficiais das empresas e dos fundos, com o que a pessoa já viu (ADR 0060). */
import { request } from "./client";

export type NoticeKind =
  "relevant" | "results" | "report" | "meeting" | "presentation" | "holders" | "offer" | "other";
export type NoticeStatus = "seen" | "later" | "skipped";

export type Notice = {
  key: string;
  /** Vazio = o ativo não está mais na carteira nem na lista. */
  tickers: string[];
  code: string;
  watched: boolean;
  day: string;
  kind: NoticeKind;
  title: string;
  url: string;
  /** Dia da assembleia marcada. */
  event_day: string | null;
  status: NoticeStatus | null;
};

export type Notices = {
  available: boolean;
  /** Até que dia a CVM publicou. */
  published_until: string | null;
  items: Notice[];
};

export const getNotices = () => request<Notices>("/notices");

/** `null` desfaz a marca. */
export const markNotices = (keys: readonly string[], status: NoticeStatus | null) =>
  request<void>("/notices/marks", {
    method: "PUT",
    body: JSON.stringify({ keys, status }),
    headers: { "Content-Type": "application/json" },
  });

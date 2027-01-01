/** Comunicados: nomes, filtros e as assembleias que vêm aí. */
import type { Notice, NoticeKind, NoticeStatus } from "@/lib/api";

export const KINDS: readonly { value: NoticeKind; label: string }[] = [
  { value: "relevant", label: "Fato relevante" },
  { value: "results", label: "Resultado" },
  { value: "report", label: "Relatório gerencial" },
  { value: "meeting", label: "Assembleia" },
  { value: "presentation", label: "Apresentação" },
  { value: "holders", label: "Aviso aos acionistas" },
  { value: "offer", label: "Oferta de cotas" },
  { value: "other", label: "Outros comunicados" },
];

export const kindLabel = (kind: NoticeKind) =>
  KINDS.find((item) => item.value === kind)?.label ?? "Comunicado";

/** "new" = ainda sem marca. */
export type Shelf = "new" | NoticeStatus;

export const SHELVES: readonly { value: Shelf; label: string }[] = [
  { value: "new", label: "Para ver" },
  { value: "later", label: "Ver depois" },
  { value: "seen", label: "Já vi" },
  { value: "skipped", label: "Dispensados" },
];

export const PERIODS = [
  { value: 30, label: "30 dias" },
  { value: 90, label: "90 dias" },
  { value: 180, label: "6 meses" },
] as const;
export type PeriodDays = (typeof PERIODS)[number]["value"];

/** O nome do ativo no comunicado: os códigos da pessoa ou, já vendido, as quatro letras. */
export const noticeAsset = (notice: Notice) => notice.tickers.join(" e ") || notice.code;

export function daysBefore(today: string, days: number): string {
  const date = new Date(`${today}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - days);
  return date.toISOString().slice(0, 10);
}

export type NoticeFilter = {
  shelf: Shelf;
  days: PeriodDays;
  asset: string | null;
  kind: NoticeKind | null;
};

/** O período só limita os novos: o que a pessoa marcou aparece inteiro. */
export function filterNotices(
  items: readonly Notice[],
  filter: NoticeFilter,
  today: string,
): Notice[] {
  const since = daysBefore(today, filter.days);
  return items.filter(
    (item) =>
      (item.status ?? "new") === filter.shelf &&
      (filter.shelf !== "new" || item.day >= since) &&
      (filter.asset === null || noticeAsset(item) === filter.asset) &&
      (filter.kind === null || item.kind === filter.kind),
  );
}

export type Meeting = { asset: string; day: string; notices: Notice[] };

/** Assembleias de hoje em diante, da mais próxima: uma por ativo e dia, com os documentos dela. */
export function nextMeetings(items: readonly Notice[], today: string): Meeting[] {
  const found = new Map<string, Meeting>();
  for (const item of items) {
    if (!item.event_day || item.event_day < today || item.tickers.length === 0) continue;
    const asset = noticeAsset(item);
    const key = `${item.event_day} ${asset}`;
    const meeting = found.get(key) ?? { asset, day: item.event_day, notices: [] };
    meeting.notices.push(item);
    found.set(key, meeting);
  }
  return [...found].sort(([a], [b]) => a.localeCompare(b)).map(([, meeting]) => meeting);
}

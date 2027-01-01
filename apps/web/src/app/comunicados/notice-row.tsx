"use client";

import { ROW_LINK, ROW_QUIET } from "@/components/ui";
import type { Notice, NoticeStatus } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { kindLabel, noticeAsset } from "@/lib/notices";

const ACTIONS: readonly { status: NoticeStatus; label: string }[] = [
  { status: "seen", label: "Já vi" },
  { status: "later", label: "Ver depois" },
  { status: "skipped", label: "Dispensar" },
];

/** Um comunicado: de quem, o que é, o link oficial e o que fazer com ele. */
export function NoticeRow({
  notice,
  busy,
  mark,
}: {
  notice: Notice;
  busy: boolean;
  mark: (keys: string[], status: NoticeStatus | null) => Promise<void>;
}) {
  const asset = noticeAsset(notice);
  const about = `${asset}, ${notice.title}`;
  return (
    <li className="flex flex-col gap-x-6 gap-y-2 py-3 md:flex-row md:items-center md:justify-between">
      <div className="min-w-0">
        <p className="text-muted text-xs">
          <span className="text-ink font-semibold">{asset}</span> · {kindLabel(notice.kind)} ·{" "}
          {formatDate(notice.day)}
          {notice.watched && notice.tickers.length > 0 && " · acompanhando"}
          {notice.event_day && ` · reunião em ${formatDate(notice.event_day)}`}
        </p>
        <a
          href={notice.url}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`${notice.title} (abre o documento em outra aba)`}
          className="focus-visible:outline-brand text-sm font-medium break-words underline-offset-2 hover:underline focus-visible:outline-2"
        >
          {notice.title} <span aria-hidden="true">↗</span>
        </a>
      </div>
      <div className="flex shrink-0 flex-wrap gap-x-4">
        {ACTIONS.filter((action) => action.status !== notice.status).map((action) => (
          <button
            key={action.status}
            type="button"
            disabled={busy}
            aria-label={`${action.label}: ${about}`}
            onClick={() => void mark([notice.key], action.status)}
            className={action.status === "seen" ? ROW_LINK : ROW_QUIET}
          >
            {action.label}
          </button>
        ))}
        {notice.status && (
          <button
            type="button"
            disabled={busy}
            aria-label={`Voltar para ver: ${about}`}
            onClick={() => void mark([notice.key], null)}
            className={ROW_QUIET}
          >
            Desfazer
          </button>
        )}
      </div>
    </li>
  );
}

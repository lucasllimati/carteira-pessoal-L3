"use client";

import { useState } from "react";

import { Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import {
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  CHIP,
  FIELD,
  LABEL,
  NOTICE,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import {
  filterNotices,
  KINDS,
  nextMeetings,
  noticeAsset,
  type NoticeFilter,
  PERIODS,
  SHELVES,
} from "@/lib/notices";

import { NoticeRow } from "./notice-row";

const PAGE = 30;
/** O que a API aceita de uma vez. */
const BATCH = 500;

const EMPTY: Record<NoticeFilter["shelf"], string> = {
  new: "Nada novo para ver com esses filtros.",
  later: "Nada guardado para depois.",
  seen: "O que você marcar como visto fica guardado aqui.",
  skipped: "Nada dispensado.",
};

/** Comunicados oficiais dos ativos da pessoa, como lista de conferência. */
export function NoticesView() {
  const { state, reload } = useResource(api.getNotices);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (state.kind === "loading")
    return <Skeleton label="Lendo os comunicados na CVM…" className="h-[32rem]" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;

  const mark = async (keys: string[], status: api.NoticeStatus | null) => {
    setBusy(true);
    setError(null);
    try {
      for (let i = 0; i < keys.length; i += BATCH)
        await api.markNotices(keys.slice(i, i + BATCH), status);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não deu certo.");
    } finally {
      await reload();
      setBusy(false);
    }
  };
  return <NoticeBoard data={state.data} today={todayIso()} busy={busy} error={error} mark={mark} />;
}

export function NoticeBoard({
  data,
  today,
  busy,
  error,
  mark,
}: {
  data: api.Notices;
  today: string;
  busy: boolean;
  error: string | null;
  mark: (keys: string[], status: api.NoticeStatus | null) => Promise<void>;
}) {
  const [filter, setFilter] = useState<NoticeFilter>({
    shelf: "new",
    days: 30,
    asset: null,
    kind: null,
  });
  const [shown, setShown] = useState(PAGE);
  const change = (patch: Partial<NoticeFilter>) => {
    setFilter({ ...filter, ...patch });
    setShown(PAGE);
  };
  const list = filterNotices(data.items, filter, today);
  const assets = [...new Set(data.items.map(noticeAsset))].sort();
  const kinds = KINDS.filter((kind) => data.items.some((item) => item.kind === kind.value));
  const meetings = nextMeetings(data.items, today);

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Comunicados</h1>
      {!data.available && (
        <p role="status" className={NOTICE}>
          A CVM não respondeu agora. Abaixo está só o que você já tinha marcado; tente de novo mais
          tarde.
        </p>
      )}
      {meetings.length > 0 && (
        <section aria-labelledby="assembleias" className={CARD}>
          <div>
            <h2 id="assembleias" className={CARD_TITLE}>
              Próximas assembleias
            </h2>
            <p className={SUBTITLE}>Reuniões em que você pode votar. A convocação diz como.</p>
          </div>
          <ul className="divide-line divide-y">
            {meetings.map((meeting) => (
              <li
                key={`${meeting.day} ${meeting.asset}`}
                className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-2.5 text-sm"
              >
                <span className="w-24 tabular-nums">{formatDate(meeting.day)}</span>
                <span className="w-24 font-semibold">{meeting.asset}</span>
                <span className="flex min-w-0 flex-wrap gap-x-4">
                  {meeting.notices.map((item) => (
                    <a
                      key={item.key}
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-brand underline underline-offset-2"
                    >
                      {item.title.split(":")[0]}
                    </a>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="comunicados" className={CARD}>
        <div>
          <h2 id="comunicados" className={CARD_TITLE}>
            O que as empresas e os fundos publicaram
          </h2>
          <p className={SUBTITLE}>
            Dos ativos que você tem ou acompanha. Abra, leia e marque: o que já viu fica guardado no
            histórico.
          </p>
        </div>
        <Segmented
          label="Situação"
          options={SHELVES.map((shelf) => ({
            ...shelf,
            count:
              shelf.value === "new" || shelf.value === "later"
                ? filterNotices(data.items, { ...filter, shelf: shelf.value }, today).length
                : undefined,
          }))}
          value={filter.shelf}
          onChange={(shelf) => change({ shelf })}
        />
        <div className="flex flex-wrap items-end gap-4">
          <label className={`${LABEL} w-44`}>
            Ativo
            <select
              className={FIELD}
              value={filter.asset ?? ""}
              onChange={(event) => change({ asset: event.target.value || null })}
            >
              <option value="">Todos</option>
              {assets.map((asset) => (
                <option key={asset}>{asset}</option>
              ))}
            </select>
          </label>
          {filter.shelf === "new" && (
            <div role="group" aria-label="Período" className="flex flex-wrap gap-2">
              {PERIODS.map((period) => (
                <button
                  key={period.value}
                  type="button"
                  aria-pressed={filter.days === period.value}
                  onClick={() => change({ days: period.value })}
                  className={CHIP}
                >
                  {period.label}
                </button>
              ))}
            </div>
          )}
        </div>
        <div role="group" aria-label="Tipo" className="flex flex-wrap gap-2">
          {[{ value: null, label: "Todos os tipos" }, ...kinds].map((kind) => (
            <button
              key={kind.label}
              type="button"
              aria-pressed={filter.kind === kind.value}
              onClick={() => change({ kind: kind.value })}
              className={CHIP}
            >
              {kind.label}
            </button>
          ))}
        </div>
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        {list.length === 0 ? (
          <p className="text-muted py-6 text-center text-sm">{EMPTY[filter.shelf]}</p>
        ) : (
          <>
            <ul className="divide-line divide-y">
              {list.slice(0, shown).map((item) => (
                <NoticeRow key={item.key} notice={item} busy={busy} mark={mark} />
              ))}
            </ul>
            {list.length > shown && (
              <ShowMore remaining={list.length - shown} onClick={() => setShown(shown + PAGE)} />
            )}
            {filter.shelf === "new" && list.length > 1 && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void mark(
                    list.map((item) => item.key),
                    "seen",
                  )
                }
                className={`${BTN_SECONDARY} self-start`}
              >
                Marcar os {list.length} desta lista como vistos
              </button>
            )}
          </>
        )}
        <p className="text-muted text-xs">
          Fonte: documentos entregues à CVM
          {data.published_until ? `, publicados até ${formatDate(data.published_until)}` : ""}. Ela
          atualiza o arquivo cerca de uma vez por semana, então um comunicado de hoje pode demorar a
          aparecer. Fundos de infraestrutura e ETFs entregam pouca coisa por lá. Nada da sua
          carteira é enviado.
        </p>
      </section>
    </div>
  );
}

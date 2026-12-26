"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import type { Snapshot } from "@/lib/api";
import { snapshotIn } from "@/lib/both-currencies";
import { type ClassKey, classNameOf } from "@/lib/class-key";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatQuantity, formatShare } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count, pick } from "@/lib/plural";
import {
  isPastDay,
  lastYearEnd,
  oneYearBefore,
  snapshotSummary,
  type SnapshotAsset,
} from "@/lib/snapshot";

const CONTROL = "border-line bg-surface min-h-11 rounded-full border px-3 py-1.5 sm:min-h-10";

/**
 * Como a carteira mudou: a foto de uma data passada (31/12, um ano atrás ou outra) ao lado
 * da de hoje, por classe, e quem entrou, saiu ou mudou de quantidade. Segue a moeda e o
 * filtro de classe da Análise. Precisa das cotações e só busca depois que a pessoa escolhe a
 * data: a aba já abre com três leituras pesadas.
 */
export function SnapshotCard({
  currency,
  rate = null,
  assetClass,
  hidden,
  quotes,
}: {
  currency: CurrencyCode;
  /** Em "Tudo", a cotação que soma os dólares em reais. */
  rate?: string | null;
  assetClass: ClassKey | null;
  hidden: boolean;
  quotes: boolean;
}) {
  const today = todayIso();
  const [choice, setChoice] = useState<"" | "year-end" | "one-year" | "other">("");
  const [other, setOther] = useState("");
  const picked =
    choice === "year-end"
      ? lastYearEnd(today)
      : choice === "one-year"
        ? oneYearBefore(today)
        : other;
  const day = isPastDay(picked, today) ? picked : null;

  return (
    <section aria-labelledby="como-mudou" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="como-mudou" className={CARD_TITLE}>
            Como a carteira mudou
          </h2>
          <p className={SUBTITLE}>
            A carteira numa data passada ao lado da de hoje. Compara o tamanho, não o ganho: o
            dinheiro que você colocou no caminho também conta. Só o que está na bolsa.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label className="flex items-center gap-2">
            <span className="text-muted">Comparar hoje com</span>
            <select
              value={choice}
              onChange={(event) => setChoice(event.target.value as typeof choice)}
              className={CONTROL}
            >
              <option value="" disabled>
                Escolha uma data
              </option>
              <option value="year-end">{formatDate(lastYearEnd(today))}</option>
              <option value="one-year">Um ano atrás</option>
              <option value="other">Outra data</option>
            </select>
          </label>
          {choice === "other" && (
            <input
              type="date"
              aria-label="Data para comparar"
              value={other}
              min="1900-01-01"
              max={today}
              onChange={(event) => setOther(event.target.value)}
              className={CONTROL}
            />
          )}
        </div>
      </div>

      {!quotes ? (
        <p className="bg-mist rounded-xl p-4 text-sm">
          Ligue as cotações para ver quanto a carteira valia em cada data.
        </p>
      ) : day === null ? (
        <p className="bg-mist rounded-xl p-4 text-sm">
          {choice === "other"
            ? "Escolha uma data anterior a hoje."
            : "Escolha uma data acima para ver o que mudou de lá para cá."}
        </p>
      ) : (
        <SnapshotResult
          key={`${currency} ${rate} ${day}`}
          currency={currency}
          rate={rate}
          day={day}
          assetClass={assetClass}
          hidden={hidden}
        />
      )}
    </section>
  );
}

function SnapshotResult({
  currency,
  rate,
  day,
  assetClass,
  hidden,
}: {
  currency: CurrencyCode;
  rate: string | null;
  day: string;
  assetClass: ClassKey | null;
  hidden: boolean;
}) {
  const load = useCallback(() => snapshotIn(currency, rate, day), [currency, rate, day]);
  const { state, reload } = useResource(load);
  if (state.kind === "error") {
    return <LoadError message={state.message} onRetry={reload} className="bg-mist" />;
  }
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-mist h-40 animate-pulse rounded-xl">
        <span className="sr-only">Montando a carteira da data escolhida…</span>
      </div>
    );
  }
  return <SnapshotComparison data={state.data} assetClass={assetClass} hidden={hidden} />;
}

export function SnapshotComparison({
  data,
  assetClass,
  hidden,
}: {
  data: Snapshot;
  assetClass: ClassKey | null;
  hidden: boolean;
}) {
  const summary = snapshotSummary(data.assets, assetClass, hidden);
  const money = (amount: string) => formatMoney(amount, data.currency, hidden);
  const day = formatDate(data.day);
  if (summary.then.count === 0) {
    return (
      <p className="bg-mist rounded-xl p-4 text-sm">
        Em {day} você ainda não tinha ativos {assetClass ? "desta classe" : "nesta moeda"}. Escolha
        uma data mais recente.
      </p>
    );
  }
  const changed = (asset: SnapshotAsset) =>
    `${formatQuantity(asset.then.quantity, hidden)} → ${formatQuantity(asset.now.quantity, hidden)}`;
  const cell = (value: string, share: string | null) => (
    <td className="py-2 pl-3 text-right align-top whitespace-nowrap tabular-nums">
      <span className="block">{money(value)}</span>
      {share !== null && (
        <span className="text-muted block text-xs">{formatShare(share, hidden)}</span>
      )}
    </td>
  );
  return (
    <>
      <table className="w-full text-sm">
        <caption className="sr-only">Valor e parte de cada classe em {day} e hoje</caption>
        <thead>
          <tr className="text-muted border-line border-b text-xs">
            <th scope="col" className="py-2 text-left font-medium">
              Classe
            </th>
            <th scope="col" className="py-2 pl-3 text-right font-medium">
              {day}
            </th>
            <th scope="col" className="py-2 pl-3 text-right font-medium">
              Hoje
            </th>
          </tr>
        </thead>
        <tbody>
          {summary.byClass.map((row) => (
            <tr key={row.assetClass} className="border-line border-b">
              <th scope="row" className="py-2 text-left align-top font-medium">
                {row.name}
              </th>
              {cell(row.then, row.thenShare)}
              {cell(row.now, row.nowShare)}
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="font-semibold">
            <th scope="row" className="py-2 text-left align-top">
              Total
              <span className="text-muted block text-xs font-normal">
                {summary.then.count} → {count(summary.now.count, "ativo")}
              </span>
            </th>
            {cell(summary.then.total, null)}
            {cell(summary.now.total, null)}
          </tr>
        </tfoot>
      </table>

      <div className="grid gap-4 sm:grid-cols-2">
        <Group
          title="Entraram"
          rows={summary.entered}
          detail={(a) => money(a.now.value)}
          empty="Nenhum ativo novo desde então."
        />
        <Group
          title="Saíram"
          rows={summary.left}
          detail={(a) => money(a.then.value)}
          empty="Nenhum ativo saiu desde então."
        />
        <Group
          title="Aumentou a quantidade"
          rows={summary.more}
          detail={changed}
          empty="Nenhum ativo com mais quantidade."
        />
        <Group
          title="Diminuiu a quantidade"
          rows={summary.less}
          detail={changed}
          empty="Nenhum ativo com menos quantidade."
        />
      </div>
      <p className="text-muted max-w-prose text-xs">
        A quantidade muda com compras e vendas, e também com desdobramento, grupamento e
        bonificação.
        {summary.atCost > 0 &&
          ` ${count(summary.atCost, "ativo")} sem preço numa das datas ${pick(summary.atCost, "entra", "entram")} pelo custo.`}
      </p>
    </>
  );
}

const VISIBLE = 5;

function Group({
  title,
  rows,
  detail,
  empty,
}: {
  title: string;
  rows: SnapshotAsset[];
  detail: (asset: SnapshotAsset) => string;
  empty: string;
}) {
  const item = (row: SnapshotAsset) => (
    <li key={row.ticker} className="flex items-baseline justify-between gap-3 text-sm">
      <span className="min-w-0 truncate">
        <span className="font-semibold">{row.ticker}</span>{" "}
        <span className="text-muted text-xs">{classNameOf(row)}</span>
      </span>
      <span className="whitespace-nowrap tabular-nums">{detail(row)}</span>
    </li>
  );
  const rest = rows.slice(VISIBLE);
  return (
    <div className="bg-mist flex min-w-0 flex-col gap-2 rounded-xl p-4">
      <h3 className="text-sm font-semibold">
        {title}
        {rows.length > 0 && <span className="text-muted font-normal"> ({rows.length})</span>}
      </h3>
      {rows.length === 0 ? (
        <p className="text-muted text-sm">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-1.5">{rows.slice(0, VISIBLE).map(item)}</ul>
      )}
      {rest.length > 0 && (
        <details>
          <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center text-sm font-medium focus-visible:outline-2 sm:min-h-8">
            Ver mais {rest.length}
          </summary>
          <ul className="flex flex-col gap-1.5">{rest.map(item)}</ul>
        </details>
      )}
    </div>
  );
}

"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { isRate } from "@/lib/decimal";
import { consolidate } from "@/lib/family";
import { formatDate, formatMoney, formatShare, toChartNumber } from "@/lib/format";

const SECONDARY =
  "border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm font-semibold focus-visible:outline-2";
const CARD = "bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6";

/**
 * Patrimônio da família (ADR 0021): o seu somado às carteiras compartilhadas com você,
 * em reais, por pessoa e por classe. Só carrega quando a pessoa pede, porque cada carga
 * fica registrada na conta de quem compartilhou.
 */
export function FamilyOverviewCard() {
  const [open, setOpen] = useState(false);
  return (
    <section aria-labelledby="familia-soma" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="familia-soma" className="font-display text-lg font-semibold">
          Patrimônio da família
        </h2>
        {!open && (
          <button type="button" onClick={() => setOpen(true)} className={PRIMARY}>
            Somar
          </button>
        )}
      </div>
      {open ? (
        <Overview />
      ) : (
        <p className="text-muted text-sm">
          Soma os seus investimentos com as carteiras compartilhadas com você. Cada soma fica
          registrada na conta de quem compartilhou.
        </p>
      )}
    </section>
  );
}

function Overview() {
  const [quotes, setQuotes] = useState(false);
  const load = useCallback(() => api.getFamilyOverview(quotes), [quotes]);
  const { state, reload } = useResource(load);

  if (state.kind === "loading") {
    return (
      <div role="status" aria-label="Somando a família" className="animate-pulse">
        <div className="bg-mist h-40 rounded-xl" />
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <Result data={state.data} quotes={quotes} onQuotes={() => setQuotes(!quotes)} />;
}

const NO_RATE = { rate: null, date: null };

function Result({
  data,
  quotes,
  onQuotes,
}: {
  data: api.FamilyOverview;
  quotes: boolean;
  onQuotes: () => void;
}) {
  const { hidden } = usePortfolio();
  const hasDollar = data.people.some((p) => p.classes.some((c) => c.currency === "USD"));
  const loadRate = useCallback(
    () => (hasDollar ? api.getPtax() : Promise.resolve(NO_RATE)),
    [hasDollar],
  );
  const ptax = useResource(loadRate);
  if (hasDollar && ptax.state.kind === "loading") {
    return (
      <p role="status" className="text-muted text-sm">
        Buscando a cotação do dólar…
      </p>
    );
  }
  const rateData = ptax.state.kind === "ready" ? ptax.state.data : NO_RATE;
  const rate = rateData.rate && isRate(rateData.rate) ? rateData.rate : null;
  const sum = consolidate(data.people, rate);
  const money = (value: string) => formatMoney(value, "BRL", hidden);

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-muted text-sm">Total em reais</p>
          <p className="font-display text-3xl font-semibold tabular-nums">{money(sum.total)}</p>
          <p className="text-muted text-xs">
            {data.quotes_requested ? "Com cotações onde permitido" : "Ações e fundos pelo custo"}
            {rate && rateData.date
              ? ` · dólar a ${rate.replace(".", ",")} (PTAX de ${formatDate(rateData.date)})`
              : ""}
          </p>
        </div>
        <button type="button" aria-pressed={quotes} onClick={onQuotes} className={SECONDARY}>
          {quotes ? "Ver pelo custo" : "Ver com cotações"}
        </button>
      </div>

      {sum.dollarsLeftOut !== "0.00" && (
        <p role="note" className="bg-mist rounded-xl p-3 text-sm">
          Sem a cotação do dólar, {formatMoney(sum.dollarsLeftOut, "USD", hidden)} ficaram fora do
          total.
        </p>
      )}
      {data.skipped.length > 0 && (
        <div role="note" className="bg-mist rounded-xl p-3 text-sm">
          <p className="font-semibold">Fora da soma agora:</p>
          <ul className="list-disc pl-5">
            {data.skipped.map((s) => (
              <li key={s.share_id} className="break-words">
                “{s.portfolio_name}”, de {s.owner_email}: {s.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-2 font-semibold">Por pessoa</h3>
        <ul className="flex flex-col gap-3">
          {data.people.map((person, index) => {
            const part = sum.people[index];
            return (
              <li key={person.email ?? "voce"} className="flex flex-col gap-1 text-sm">
                <p className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 font-semibold break-all">
                    {person.is_self ? "Você" : person.email}
                  </span>
                  <span className="tabular-nums">
                    {money(part.value)} · {formatShare(part.share, hidden)}
                  </span>
                </p>
                <span className="text-muted text-xs break-words">
                  {person.portfolios.length === 0
                    ? "Nenhuma carteira"
                    : person.portfolios.map((p) => p.name).join(", ")}
                </span>
                <Bar value={hidden ? 0 : toChartNumber(part.share)} />
              </li>
            );
          })}
        </ul>
      </div>

      <div>
        <h3 className="mb-2 font-semibold">Por classe</h3>
        {sum.classes.length === 0 ? (
          <p className="text-muted text-sm">
            Ainda não há investimentos para somar. Importe lançamentos ou cadastre um investimento.
          </p>
        ) : (
          <ul className="flex flex-col gap-3">
            {sum.classes.map((slice) => (
              <li key={slice.assetClass} className="flex flex-col gap-1 text-sm">
                <p className="flex items-baseline justify-between gap-3">
                  <span className="font-semibold">{CLASS_LABEL[slice.assetClass]}</span>
                  <span className="tabular-nums">
                    {money(slice.value)} · {formatShare(slice.share, hidden)}
                  </span>
                </p>
                <Bar value={hidden ? 0 : toChartNumber(slice.share)} />
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="text-muted text-xs">
        Contas e cartões de Finanças não entram. Só leitura: nada aqui muda as carteiras de ninguém.
      </p>
    </div>
  );
}

function Bar({ value }: { value: number }) {
  return (
    <span aria-hidden="true" className="bg-mist h-1.5 rounded-full">
      <span className="bg-brand block h-full rounded-full" style={{ width: `${value}%` }} />
    </span>
  );
}

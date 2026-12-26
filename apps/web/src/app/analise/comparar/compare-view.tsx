"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback } from "react";

import { AssetLink } from "@/components/asset-link";
import { Pulse } from "@/components/card";
import { EmptyScreen } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { PortfolioUnavailable } from "@/components/service-status";
import { CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import {
  compareLines,
  comparePair,
  type CompareLine,
  type CompareSide,
} from "@/lib/compare-assets";
import { todayIso } from "@/lib/forms";
import { periodStart } from "@/lib/returns";
import { whenFree } from "@/lib/when-free";

/** Dois ativos da carteira na mesma tabela (`/analise/comparar?a=ITSA4&b=BBAS3`). */
export function CompareView() {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  const params = useSearchParams();
  const router = useRouter();
  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    if (status.kind === "loading")
      return <Pulse label="Lendo a carteira…" className="bg-mist h-64 rounded-2xl" />;
  }
  const positions = data?.positions ?? [];
  const pair = comparePair(positions, params.get("a"), params.get("b"));
  if (pair === null) {
    return (
      <EmptyScreen title="Compare dois ativos">
        Quando você tiver pelo menos dois ativos na carteira, dá para ver os dois lado a lado aqui.
      </EmptyScreen>
    );
  }
  const [first, second] = pair;
  const choose = (a: string, b: string) =>
    router.replace(`/analise/comparar?${new URLSearchParams({ a, b }).toString()}`, {
      scroll: false,
    });
  const codes = positions.map((p) => p.ticker).sort();
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Comparar dois ativos</h1>
      {!quotes && (
        <QuotesInvite
          tone="warn"
          reason="Ligue as cotações para ver preço, P/VP e rentabilidade."
        />
      )}
      <section aria-labelledby="comparar-ativos" className={`${CARD} min-w-0`}>
        <div>
          <h2 id="comparar-ativos" className={CARD_TITLE}>
            Dois ativos lado a lado
          </h2>
          <p className={SUBTITLE}>
            Mais alto nem sempre é melhor: olhe o conjunto. Não é recomendação de compra ou venda.
          </p>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:max-w-md">
          <Pick
            label="Primeiro"
            value={first.ticker}
            codes={codes.filter((code) => code !== second.ticker)}
            onChange={(code) => choose(code, second.ticker)}
          />
          <Pick
            label="Segundo"
            value={second.ticker}
            codes={codes.filter((code) => code !== first.ticker)}
            onChange={(code) => choose(first.ticker, code)}
          />
        </div>
        <Comparison
          key={`${first.ticker}-${second.ticker}-${String(quotes)}`}
          pair={pair}
          quotes={quotes}
          hidden={hidden}
        />
      </section>
    </div>
  );
}

function Pick({
  label,
  value,
  codes,
  onChange,
}: {
  label: string;
  value: string;
  codes: string[];
  onChange: (code: string) => void;
}) {
  return (
    <label className={LABEL}>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className={FIELD}>
        {codes.map((code) => (
          <option key={code}>{code}</option>
        ))}
      </select>
    </label>
  );
}

/** Uma fonte fora do ar tira só as linhas dela; a sessão vencida segue para a moldura. */
const orNull = <T,>(read: Promise<T>): Promise<T | null> =>
  read.catch((error: unknown) => {
    if (error instanceof api.UnauthorizedError) throw error;
    return null;
  });

async function loadPair(first: Position, second: Position, quotes: boolean) {
  const pair = [first, second];
  const of = (name: Position["asset_class"]) =>
    pair.filter((p) => p.asset_class === name).map((p) => p.ticker);
  const [stocks, funds] = [of("acoes"), of("fiis")];
  const since = periodStart("12m", todayIso());
  // Os relatórios da mesma pessoa rodam um por vez no servidor: um depois do outro.
  const returnsOf = (p: Position) =>
    orNull(whenFree(() => api.getReturns(p.currency, true, since, false, false, p.ticker)));
  const both = async () => [await returnsOf(first), await returnsOf(second)];
  const [companies, reports, events, returns] = await Promise.all([
    stocks.length > 0 ? orNull(api.getCompanyReports(stocks)) : null,
    funds.length > 0 ? orNull(api.getFundReports(funds)) : null,
    orNull(api.listCorporateEvents()),
    quotes ? both() : [null, null],
  ]);
  const missing = [
    stocks.length > 0 && companies === null && "balanços das empresas",
    funds.length > 0 && reports === null && "informes dos fundos",
    quotes && returns.includes(null) && "rentabilidade",
  ].filter((name) => name !== false);
  const sides = pair.map((position, i): CompareSide => ({
    position,
    company: companies?.items.find((c) => c.ticker === position.ticker) ?? null,
    fund: reports?.items.find((f) => f.ticker === position.ticker) ?? null,
    returns: returns[i],
  }));
  return { sides, events: events ?? [], missing };
}

function Comparison({
  pair: [first, second],
  quotes,
  hidden,
}: {
  pair: [Position, Position];
  quotes: boolean;
  hidden: boolean;
}) {
  const load = useCallback(() => loadPair(first, second, quotes), [first, second, quotes]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return <Pulse label="Comparando os dois ativos…" className="bg-mist h-72 rounded-xl" />;
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <>
      <CompareTable
        codes={[first.ticker, second.ticker]}
        lines={compareLines(state.data.sides, state.data.events, hidden)}
      />
      {state.data.missing.length > 0 && (
        <p className="text-muted text-xs">Sem {state.data.missing.join(", ")} agora.</p>
      )}
    </>
  );
}

export function CompareTable({ codes, lines }: { codes: string[]; lines: CompareLine[] }) {
  return (
    <table className="w-full table-fixed text-sm">
      <thead>
        <tr>
          <th scope="col" className="w-2/5 py-2 text-left font-medium">
            <span className="sr-only">Informação</span>
          </th>
          {codes.map((code) => (
            <th key={code} scope="col" className="py-2 pl-3 text-right font-semibold">
              <AssetLink ticker={code} />
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-line divide-y">
        {lines.map((line) => (
          <tr key={line.label}>
            <th scope="row" className="py-2.5 text-left font-medium">
              {line.label}
              {line.hint && (
                <span className="text-muted block text-xs font-normal">{line.hint}</span>
              )}
            </th>
            {line.values.map((value, i) => (
              <td key={codes[i]} className="py-2.5 pl-3 text-right tabular-nums">
                {value}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

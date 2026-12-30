"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useId, useState } from "react";

import { AssetLink } from "@/components/asset-link";
import { Pulse } from "@/components/card";
import { IndexChart } from "@/components/charts/index-chart";
import { EmptyScreen } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { Segmented } from "@/components/segmented";
import { PortfolioUnavailable } from "@/components/service-status";
import { BTN_SECONDARY, CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { comparedCodes, MAX_SIDE, ownLines, withCode } from "@/lib/compare-assets";
import { formatDate, formatMonth, formatPercent, formatPrice, toChartNumber } from "@/lib/format";
import { type Facts, loadFacts, placesOf, usedIndicators } from "@/lib/indicators";
import { count } from "@/lib/plural";
import { indexPct } from "@/lib/returns";

/** Cor fixa por lugar na lista: tirar um ativo não troca a cor dos que ficam antes dele. */
const COLORS = ["--series-1", "--cat-1", "--cat-2", "--cat-6", "--cat-5"].map((c) => `var(${c})`);
const YEARS = [
  { value: "1", label: "12 meses" },
  { value: "2", label: "2 anos" },
  { value: "5", label: "5 anos" },
] as const;
type Years = (typeof YEARS)[number]["value"];

const loadWatched = () => api.getWatchlist(false);

/** Até cinco ativos, da carteira ou de fora (`/analise/comparar?ativos=ITSA4,WEGE3`). */
export function CompareView() {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  const params = useSearchParams();
  const router = useRouter();
  const watched = useResource(loadWatched).state;
  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    if (status.kind === "loading")
      return <Pulse label="Lendo a carteira…" className="bg-mist h-64 rounded-2xl" />;
  }
  const positions = data?.positions ?? [];
  const codes = comparedCodes(positions, params);
  const choose = (next: string[]) =>
    router.replace(`/analise/comparar?${new URLSearchParams({ ativos: next.join() }).toString()}`, {
      scroll: false,
    });
  const known = [
    ...positions.map((p) => p.ticker),
    ...(watched.kind === "ready" ? watched.data.items.map((w) => w.ticker) : []),
  ];
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Comparar ativos</h1>
      <section aria-labelledby="comparar-ativos" className={`${CARD} min-w-0`}>
        <div>
          <h2 id="comparar-ativos" className={CARD_TITLE}>
            Ativos lado a lado
          </h2>
          <p className={SUBTITLE}>
            Até {MAX_SIDE}, da carteira ou de fora. O lugar de cada um vale só entre os que estão
            aqui, e 1º não quer dizer melhor: olhe o conjunto. Não é recomendação de compra ou
            venda.
          </p>
        </div>
        <Picker codes={codes} known={known} onChange={choose} />
        {!quotes ? (
          <QuotesInvite
            tone="warn"
            reason="Ligue as cotações para comparar preço, proventos e rentabilidade."
          />
        ) : codes.length === 0 ? (
          <EmptyScreen title="Escolha os ativos">
            Digite o código de cada ativo acima, como ITSA4 ou AAPL.
          </EmptyScreen>
        ) : (
          <Comparison key={codes.join()} codes={codes} positions={positions} hidden={hidden} />
        )}
      </section>
    </div>
  );
}

function Picker({
  codes,
  known,
  onChange,
}: {
  codes: string[];
  known: string[];
  onChange: (codes: string[]) => void;
}) {
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const id = useId();
  return (
    <form
      aria-label="Escolher os ativos"
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        const next = withCode(codes, typed);
        if (typeof next === "string") return setProblem(next);
        setProblem(null);
        setTyped("");
        onChange(next);
      }}
    >
      <div className="flex flex-wrap items-end gap-2">
        <label className={`${LABEL} w-40`}>
          Acrescentar ativo
          <input
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            list={`${id}-codigos`}
            maxLength={12}
            placeholder="WEGE3, AAPL"
            autoComplete="off"
            autoCapitalize="characters"
            aria-invalid={problem !== null}
            aria-describedby={problem ? `${id}-erro` : undefined}
            className={FIELD}
          />
        </label>
        <datalist id={`${id}-codigos`}>
          {[...new Set(known)]
            .filter((code) => !codes.includes(code))
            .sort()
            .map((code) => (
              <option key={code} value={code} />
            ))}
        </datalist>
        <button type="submit" className={BTN_SECONDARY}>
          Acrescentar
        </button>
      </div>
      <ul className="flex flex-wrap gap-2" aria-label="Ativos na comparação">
        {codes.map((code, i) => (
          <li key={code}>
            <button
              type="button"
              aria-label={`Tirar ${code} da comparação`}
              onClick={() => {
                setProblem(null);
                onChange(codes.filter((other) => other !== code));
              }}
              className="border-line hover:border-muted focus-visible:outline-brand inline-flex min-h-9 items-center gap-2 rounded-full border px-3 text-sm font-semibold focus-visible:outline-2"
            >
              <span
                aria-hidden="true"
                className="size-2.5 rounded-sm forced-color-adjust-none"
                style={{ background: COLORS[i] }}
              />
              {code}
              <span aria-hidden="true">×</span>
            </button>
          </li>
        ))}
      </ul>
      {problem && (
        <p id={`${id}-erro`} role="alert" className="text-loss text-sm">
          {problem}
        </p>
      )}
    </form>
  );
}

function Comparison({
  codes,
  positions,
  hidden,
}: {
  codes: string[];
  positions: Position[];
  hidden: boolean;
}) {
  const [years, setYears] = useState<Years>("1");
  const [income, setIncome] = useState(true);
  const load = useCallback(() => loadFacts(codes, { years: Number(years) }), [codes, years]);
  const { state, reload } = useResource(load);
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <Segmented
          label="Período da comparação"
          value={years}
          onChange={setYears}
          options={YEARS}
        />
        <Segmented
          label="O que o gráfico conta"
          value={income ? "com" : "sem"}
          onChange={(next) => setIncome(next === "com")}
          options={[
            { value: "com", label: "Com proventos" },
            { value: "sem", label: "Só o preço" },
          ]}
        />
      </div>
      {state.kind === "loading" ? (
        <Pulse label="Comparando os ativos…" className="bg-mist h-72 rounded-xl" />
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : (
        <>
          <CompareChart days={state.data.days} facts={state.data.facts} income={income} />
          <CompareTable facts={state.data.facts} own={ownLines(codes, positions, hidden)} />
          {state.data.missing.length > 0 && (
            <p className="text-muted text-xs">Sem {state.data.missing.join(" e ")} agora.</p>
          )}
          <p className="text-muted text-xs">
            Em reais: o ativo em dólar entra com o dólar de cada dia. Os proventos são brutos. Sem
            preço no período inteiro, o ativo fica fora do gráfico.
          </p>
        </>
      )}
    </>
  );
}

function CompareChart({
  days,
  facts,
  income,
}: {
  days: string[];
  facts: Facts[];
  income: boolean;
}) {
  const series = facts.flatMap(({ code, side }, i) => {
    const values = (income ? side?.values : side?.price_values) ?? [];
    const total = income ? side?.total : side?.price_total;
    if (total == null) return [];
    return [
      {
        key: code,
        name: code,
        color: COLORS[i],
        values: values.map((v) => (v === null ? null : toChartNumber(v))),
        texts: values.map((v) => (v === null ? "—" : formatPercent(indexPct(v)))),
      },
    ];
  });
  if (series.length === 0)
    return <p className="text-muted text-sm">Nenhum destes ativos tem preço no período inteiro.</p>;
  return (
    <IndexChart
      dates={days}
      labels={days.map((day) => formatMonth(day.slice(0, 7)))}
      titles={days.map(formatDate)}
      series={series}
      ariaLabel={`Rentabilidade de ${series.map((s) => s.name).join(", ")}, ${income ? "com proventos" : "só o preço"}`}
    />
  );
}

/** Uma linha por indicador, com o lugar de cada ativo; no celular, o nome vem em cima dos números. */
export function CompareTable({
  facts,
  own,
}: {
  facts: Facts[];
  own: { label: string; hint: string; values: string[] }[];
}) {
  const grid = {
    "--ativos": `repeat(${facts.length}, minmax(0, 1fr))`,
  } as React.CSSProperties;
  const ROW =
    "grid grid-cols-(--ativos) items-start gap-x-2 gap-y-1 py-2.5 sm:grid-cols-[minmax(0,14rem)_var(--ativos)]";
  const NAME = "col-span-full text-left text-sm font-medium sm:col-span-1";
  const lines = usedIndicators(facts).map((indicator) => {
    const places = placesOf(facts, indicator);
    return {
      label: indicator.label,
      hint: indicator.hint,
      cells: facts.map(({ code }) => {
        const found = places.find((p) => p.code === code);
        return {
          text: found ? indicator.text(found.value) : "—",
          // Um só não tem colocação.
          place: found && places.length > 1 ? found.place : null,
        };
      }),
    };
  });
  const price = {
    label: "Último preço",
    hint: "O fechamento mais novo, na moeda do ativo",
    cells: facts.map(({ side }) => ({
      text: side?.last_close ? formatPrice(side.last_close, side.currency) : "—",
      place: null,
    })),
  };
  const mine = own.map(({ label, hint, values }) => ({
    label,
    hint,
    cells: values.map((text) => ({ text, place: null })),
  }));
  return (
    <div role="table" aria-label="Indicadores de cada ativo" style={grid} className="text-sm">
      <div role="row" className={ROW}>
        <span role="columnheader" className="sr-only sm:not-sr-only">
          <span className="sr-only">Indicador</span>
        </span>
        {facts.map(({ code }) => (
          <span key={code} role="columnheader" className="text-right font-semibold">
            <AssetLink ticker={code} />
          </span>
        ))}
      </div>
      {[price, ...lines, ...mine].map((line) => (
        <div key={line.label} role="row" className={`border-line border-t ${ROW}`}>
          <span role="rowheader" className={NAME}>
            {line.label}
            {line.hint && <span className="text-muted block text-xs font-normal">{line.hint}</span>}
          </span>
          {line.cells.map((cell, i) => (
            <span
              key={facts[i].code}
              role="cell"
              className="text-right text-xs tabular-nums sm:text-sm"
            >
              {cell.text}
              {cell.place !== null && (
                <span
                  className={`block text-xs ${cell.place === 1 ? "text-ink font-semibold" : "text-muted"}`}
                >
                  {cell.place}º<span className="sr-only"> lugar</span>
                </span>
              )}
            </span>
          ))}
        </div>
      ))}
      {facts.some((f) => f.side === null) && (
        <p className="text-muted pt-2 text-xs">
          {count(facts.filter((f) => f.side === null).length, "ativo", "ativos")} sem resposta do
          Yahoo: confira o código.
        </p>
      )}
    </div>
  );
}

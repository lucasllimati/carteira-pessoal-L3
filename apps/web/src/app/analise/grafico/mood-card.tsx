"use client";

import { Pulse } from "@/components/card";
import { IndexChart } from "@/components/charts/index-chart";
import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { type Resource, useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMonth } from "@/lib/format";
import { MOOD_LABEL, moodStats } from "@/lib/mood";

/** O humor do mercado de cripto: o índice de medo e ganância, com a fonte à vista. */
export function MoodCard() {
  const { state, reload } = useResource(api.getCryptoMood);
  return <MoodPanel state={state} reload={reload} />;
}

export function MoodPanel({
  state,
  reload,
}: {
  state: Resource<api.MoodDay[]>;
  reload: () => Promise<void>;
}) {
  const days = state.kind === "ready" ? state.data : [];
  const now = days.at(-1);
  return (
    <section aria-labelledby="humor" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="humor" className={CARD_TITLE}>
          Medo e ganância em cripto
        </h2>
        <p className={SUBTITLE}>
          De 0 (medo extremo) a 100 (ganância extrema), quase todo sobre o Bitcoin. Mostra o humor
          do mercado, não o que fazer. Fonte:{" "}
          <a
            href="https://alternative.me/crypto/fear-and-greed-index/"
            target="_blank"
            rel="noopener noreferrer"
            className="text-brand underline underline-offset-4"
          >
            alternative.me
          </a>
          .
        </p>
      </div>
      {state.kind === "loading" && <Pulse label="Buscando o índice…" className="bg-mist h-40" />}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && !now && (
        <p className="text-muted text-sm">A fonte não respondeu agora.</p>
      )}
      {now && (
        <>
          <p>
            <span className="font-display text-3xl font-semibold tabular-nums">{now.value}</span>{" "}
            <span className="font-semibold">{MOOD_LABEL[now.mood]}</span>{" "}
            <span className="text-muted text-sm">em {formatDate(now.date)}</span>
          </p>
          <StatRow stats={moodStats(days)} />
          {days.length > 1 && (
            <IndexChart
              series={[
                {
                  key: "mood",
                  name: "Índice",
                  color: "var(--series-1)",
                  values: days.map((d) => d.value),
                  texts: days.map((d) => `${d.value} · ${MOOD_LABEL[d.mood]}`),
                  main: true,
                },
              ]}
              dates={days.map((d) => d.date)}
              labels={days.map((d) => formatMonth(d.date.slice(0, 7)))}
              titles={days.map((d) => formatDate(d.date))}
              baseline={50}
              formatTick={String}
              help={["A linha é o índice de cada dia. A linha do meio, 50, é o ponto neutro."]}
              ariaLabel="Índice de medo e ganância em cripto, dia a dia"
            />
          )}
        </>
      )}
    </section>
  );
}

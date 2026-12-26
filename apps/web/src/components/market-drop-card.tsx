"use client";

import { useCallback, useState } from "react";

import { PercentInput } from "@/components/number-input";
import { CARD, CARD_TITLE, CHIP, FIELD, KPI_3, KPI_LABEL, LABEL, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { CurrencySummary } from "@/lib/api";
import { isRate } from "@/lib/decimal";
import { formatMoney, formatShare } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { marketDrop } from "@/lib/market-drop";

const DROPS = ["10", "20", "30", "50"];
const NONE = { total: "0.00", outside: "0.00" };
const NOTHING = { net_worth: "0.00", holdings_value: "0.00" };

/** Simula uma queda da bolsa (e do dólar) nos investimentos e lembra o que a reserva cobre. */
export function MarketDropCard({
  summary,
  hidden,
}: {
  summary: readonly CurrencySummary[];
  hidden: boolean;
}) {
  const load = useCallback(
    async () => ({
      ptax: await api.getPtax().catch(() => null),
      reserve: await api.getReserve().catch(() => []),
    }),
    [],
  );
  const { state } = useResource(load);
  const [drop, setDrop] = useState("30");
  const [dollar, setDollar] = useState("0");
  const found = (currency: string) => summary.find((s) => s.currency === currency) ?? NOTHING;
  const part = (currency: string) => ({
    total: found(currency).net_worth,
    outside: found(currency).holdings_value,
  });
  const hasUsd = Number(part("USD").total) > 0;
  const rate = state.kind === "ready" ? (state.data.ptax?.rate ?? null) : null;
  // Sem cotação, a conta sai só com os reais, e a tela diz isso.
  const converts = hasUsd && rate !== null && isRate(rate);
  const waiting = hasUsd && state.kind === "loading";
  const pct = parseDecimalInput(drop, 2);
  const result =
    pct === null || waiting
      ? null
      : marketDrop({
          brl: part("BRL"),
          usd: converts ? part("USD") : NONE,
          rate: converts ? rate : null,
          drop: pct,
          dollar: converts ? dollar : "0",
        });
  const months =
    state.kind === "ready"
      ? state.data.reserve.find((r) => r.currency === "BRL")?.months_covered
      : null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);

  return (
    <section aria-labelledby="queda-titulo" className={CARD}>
      <div>
        <h2 id="queda-titulo" className={CARD_TITLE}>
          E se a bolsa cair?
        </h2>
        <p className={SUBTITLE}>
          A mesma queda em tudo o que está na bolsa. Renda fixa e outros investimentos ficam como
          estão. É para testar se você aguentaria, não uma previsão.
        </p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Queda da bolsa (%)
          <PercentInput
            value={drop}
            onChange={(e) => setDrop(e.target.value)}
            className={`${FIELD} sm:max-w-40`}
          />
        </label>
        {converts && (
          <label className={LABEL}>
            Dólar varia (%)
            <PercentInput
              allowNegative
              value={dollar}
              onChange={(e) => setDollar(e.target.value)}
              className={`${FIELD} sm:max-w-40`}
            />
          </label>
        )}
        <div role="group" aria-label="Quedas prontas" className="flex flex-wrap gap-2">
          {DROPS.map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={drop === value}
              className={CHIP}
              onClick={() => setDrop(value)}
            >
              {value}%
            </button>
          ))}
        </div>
      </div>
      {result ? (
        <dl className="grid gap-3 sm:grid-cols-3">
          <Fact
            label="Sobrariam"
            value={money(result.after)}
            note={`de ${money(result.before)} hoje`}
          />
          <Fact
            label={result.lost.startsWith("-") ? "Ganho" : "Perda"}
            value={money(result.lost.replace("-", ""))}
            note={
              result.lostPct
                ? `${formatShare(result.lostPct.replace("-", ""), hidden)} do total`
                : ""
            }
          />
          <Fact
            label="Para voltar"
            value={result.toRecover ? `+${formatShare(result.toRecover, hidden)}` : "–"}
            note="é quanto o que sobrou precisa subir"
          />
        </dl>
      ) : (
        <p role="status" className="text-muted text-sm">
          {waiting
            ? "Buscando a cotação do dólar…"
            : "Use uma queda de 0 a 100 e um dólar de -90 a 200."}
        </p>
      )}
      {hasUsd && !waiting && !converts && (
        <p className="text-muted text-sm">
          Sem cotação do dólar agora: a conta é só do que você tem em reais.
        </p>
      )}
      <p className="text-muted text-sm">
        {months && !hidden
          ? `Sua reserva fica fora da conta: ela cobre ${months.replace(".", ",")} meses de gastos, para você não precisar vender na baixa.`
          : "A reserva de emergência fica fora da conta: ela existe para você não precisar vender na baixa."}{" "}
        Não é recomendação de compra ou venda.
      </p>
    </section>
  );
}

function Fact({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="bg-mist flex flex-col gap-0.5 rounded-xl p-3">
      <dt className={KPI_LABEL}>{label}</dt>
      <dd className={KPI_3}>{value}</dd>
      <dd className="text-muted text-xs">{note}</dd>
    </div>
  );
}

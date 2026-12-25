"use client";

import { useState } from "react";

import { PercentInput } from "@/components/number-input";
import { BTN_SECONDARY, CARD, CARD_TITLE, FIELD, KPI_2, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatShare } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { type PortfolioCost, portfolioCost } from "@/lib/portfolio-cost";

/** "Quanto custa a carteira por ano" (ideia A4): negociação mais taxa de administração. */
export function CostCard({
  data,
  currency,
  hidden,
}: {
  data: api.Portfolio;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const { state, reload } = useResource(api.getAssetProfiles);
  if (state.kind !== "ready") return null;
  const year = new Date().getFullYear();
  const cost = portfolioCost(data, state.data, currency, year);
  if (cost.funds.length === 0 && cost.trading === "0.00") return null;
  return (
    <section aria-labelledby="custo-carteira" className={CARD}>
      <CostSummary cost={cost} currency={currency} hidden={hidden} year={year} />
      {cost.funds.length > 0 && <FeesForm key={currency} cost={cost} onSaved={reload} />}
    </section>
  );
}

export function CostSummary({
  cost,
  currency,
  hidden,
  year,
}: {
  cost: PortfolioCost;
  currency: CurrencyCode;
  hidden: boolean;
  year: number;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const informed = cost.funds.filter((item) => item.pct !== null).length;
  return (
    <>
      <div>
        <h2 id="custo-carteira" className={CARD_TITLE}>
          Quanto custa a carteira por ano
        </h2>
        <p className={SUBTITLE}>O que você paga para negociar e para os fundos administrarem.</p>
      </div>
      <p>
        <span className={KPI_2}>{money(cost.total)}</span>
        {cost.pct !== null && (
          <span className="text-muted text-sm"> · {formatShare(cost.pct)} do valor de hoje</span>
        )}
      </p>
      <dl className="divide-line divide-y text-sm">
        <div className="flex flex-wrap justify-between gap-x-4 py-2">
          <dt>Corretagem e taxas das notas, em {year}</dt>
          <dd className="font-medium tabular-nums">{money(cost.trading)}</dd>
        </div>
        {cost.funds.length > 0 && (
          <div className="flex flex-wrap justify-between gap-x-4 py-2">
            <dt>
              Taxa de administração, por ano
              <span className="text-muted block text-xs">
                {informed === cost.funds.length
                  ? "Todos os fundos informados"
                  : `Informada em ${informed} de ${cost.funds.length} ${cost.funds.length === 1 ? "fundo" : "fundos"}`}
              </span>
            </dt>
            <dd className="font-medium tabular-nums">{money(cost.fees)}</dd>
          </div>
        )}
      </dl>
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">Como é calculado</summary>
        <p className="text-muted mt-2 max-w-prose">
          Os custos são os das negociações lançadas neste ano, com a custódia que vier na nota. A
          taxa de administração é a que você informou, sobre o valor de hoje: ela já sai do preço da
          cota, então não é um pagamento a mais. Imposto, IOF e mensalidades da corretora não
          entram.
        </p>
      </details>
    </>
  );
}

function FeesForm({ cost, onSaved }: { cost: PortfolioCost; onSaved: () => Promise<void> }) {
  const [edited, setEdited] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const saved = (pct: string | null) => (pct ?? "").replace(".", ",");
  const changed = cost.funds.filter(
    (item) => edited[item.ticker] !== undefined && edited[item.ticker] !== saved(item.pct),
  );

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const fees: [string, string | null][] = [];
    for (const { ticker } of changed) {
      const text = edited[ticker].trim();
      const fee = text === "" ? null : parseDecimalInput(text, 4);
      if (text !== "" && (fee === null || Number(fee) > 20)) {
        setMessage({ ok: false, text: `${ticker}: use de 0 a 20 (${DECIMAL_HINT}).` });
        return;
      }
      fees.push([ticker, fee]);
    }
    setBusy(true);
    setMessage(null);
    try {
      for (const [ticker, fee] of fees) await api.saveAssetFee(ticker, fee);
      await onSaved();
      setEdited({});
      setMessage({ ok: true, text: "Taxas salvas." });
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="text-sm">
      <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center font-medium focus-visible:outline-2 sm:min-h-8">
        Informar as taxas de administração
      </summary>
      <form onSubmit={save} noValidate className="flex flex-col gap-3 pt-2">
        <p className="text-muted">
          A taxa está na página do fundo, no site da gestora ou no regulamento.
        </p>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {cost.funds.map((item) => (
            <label key={item.ticker} className="flex flex-col gap-1 font-medium">
              {item.ticker} (% ao ano)
              <PercentInput
                value={edited[item.ticker] ?? saved(item.pct)}
                onChange={(event) => {
                  setMessage(null);
                  setEdited((now) => ({ ...now, [item.ticker]: event.target.value }));
                }}
                className={FIELD}
              />
            </label>
          ))}
        </div>
        <button
          type="submit"
          disabled={busy || changed.length === 0}
          className={`${BTN_SECONDARY} self-start`}
        >
          {busy ? "Salvando…" : "Salvar taxas"}
        </button>
        <p role="status" className={message && !message.ok ? "text-loss" : "text-muted"}>
          {message?.text ?? ""}
        </p>
      </form>
    </details>
  );
}

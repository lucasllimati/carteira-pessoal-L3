"use client";

import { TermHint } from "@/components/term-hint";
import { useCallback, useState } from "react";

import { PercentInput, PriceInput } from "@/components/number-input";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { ceilingFor, DEFAULT_YIELD, shortBasis } from "@/lib/ceiling";
import { formatMoney, formatShare } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { withPremium } from "@/lib/treasury-rates";

import { usePortfolio } from "./portfolio-provider";
import { FIELD, LABEL, PRIMARY, toField } from "./trade-form";
import { BTN_SECONDARY } from "./ui";

/** O que um fundo ou ação costuma ter de pagar acima do título público, para valer o risco. */
const DEFAULT_PREMIUM = "2";

const loadPremises = () => api.getMarketPremises().catch(() => null);

/**
 * Preço teto de um ativo, na moeda dele. A sugestão Bazin só preenche o campo: quem
 * decide e salva é a pessoa.
 */
export function CeilingForm({
  position,
  hidden,
  onDone,
}: {
  position: Position;
  hidden: boolean;
  onDone: () => void;
}) {
  const { refresh } = usePortfolio();
  const [value, setValue] = useState(position.ceiling_price ? toField(position.ceiling_price) : "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { ticker, currency } = position;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh();
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const price = parseDecimalInput(value, 8);
    if (price === null || /^0+(?:\.0*)?$/.test(price)) {
      setError(`Informe o preço teto por cota; ${DECIMAL_HINT}.`);
      return;
    }
    void run(() => api.setCeiling(ticker, price));
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        O máximo que você aceita pagar por cota de {ticker}. Enquanto a cotação estiver acima dele,
        o plano de aporte deixa o ativo de fora.
      </p>
      <label className={LABEL}>
        Preço teto ({currency === "BRL" ? "R$" : "US$"})
        <PriceInput
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="0,00"
          aria-describedby={error ? "teto-erro" : undefined}
          className={FIELD}
        />
      </label>
      {position.market_price !== null && (
        <p className="text-muted text-sm tabular-nums">
          Cotação agora: {formatMoney(position.market_price, currency, hidden)}
        </p>
      )}
      {position.recurring_per_share !== null && position.bazin_ceiling !== null && (
        <Suggestion
          perShare={position.recurring_per_share}
          monthsHeld={position.months_held}
          currency={currency}
          hidden={hidden}
          onUse={(price) => setValue(toField(price))}
        />
      )}
      {error && (
        <p id="teto-erro" role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Salvar preço teto"}
        </button>
        {position.ceiling_price !== null && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.clearCeiling(ticker))}
            className={BTN_SECONDARY}
          >
            Remover preço teto
          </button>
        )}
      </div>
    </form>
  );
}

/** Método Bazin com a taxa editável, de quantos meses são os proventos e o CDI para comparar. */
function Suggestion({
  perShare,
  monthsHeld,
  currency,
  hidden,
  onUse,
}: {
  perShare: string;
  monthsHeld: number | null;
  currency: Position["currency"];
  hidden: boolean;
  onUse: (price: string) => void;
}) {
  const [rate, setRate] = useState(DEFAULT_YIELD);
  const premises = useResource(loadPremises);
  const cdi =
    premises.state.kind === "ready" ? (premises.state.data?.cdi_annual_pct ?? null) : null;
  const { quotes } = usePortfolio();
  const loadTreasury = useCallback(
    () => (currency === "BRL" && quotes ? api.getTreasuryRates(true) : Promise.resolve(null)),
    [currency, quotes],
  );
  const treasury = useResource(loadTreasury);
  const reference =
    treasury.state.kind === "ready" ? (treasury.state.data?.reference ?? null) : null;
  const [premium, setPremium] = useState(DEFAULT_PREMIUM);
  const summed = reference && withPremium(reference.rate, premium);
  const price = ceilingFor(perShare, rate);
  const basis = shortBasis(monthsHeld);
  return (
    <div className="bg-mist/60 flex flex-col gap-3 rounded-xl p-3 text-sm">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <label className={`${LABEL} w-40`}>
          Retorno desejado (% ao ano)
          <PercentInput
            value={rate}
            onChange={(event) => setRate(event.target.value)}
            className={FIELD}
          />
        </label>
        <button
          type="button"
          disabled={price === null}
          onClick={() => price !== null && onUse(price)}
          className={BTN_SECONDARY}
        >
          Usar sugestão
        </button>
      </div>
      {reference && (
        <div className="flex flex-wrap items-end justify-between gap-3">
          <label className={`${LABEL} w-40`}>
            Prêmio sobre o Tesouro (pontos)
            <PercentInput
              value={premium}
              onChange={(event) => setPremium(event.target.value)}
              className={FIELD}
            />
          </label>
          <button
            type="button"
            disabled={summed === null}
            onClick={() => summed !== null && setRate(summed)}
            className={BTN_SECONDARY}
          >
            Usar {summed === null ? "esta taxa" : `${summed}%`}
          </button>
          <p className="text-muted basis-full text-xs">
            O {reference.name} paga {reference.rate.replace(".", ",")}% ao ano acima da inflação,
            com risco menor. Some quanto a mais você quer para correr o risco deste ativo.
          </p>
        </div>
      )}
      <p aria-live="polite">
        Sugestão pelo método Bazin <TermHint term="Método Bazin" />:{" "}
        <strong className="tabular-nums">
          {price === null ? "—" : formatMoney(price, currency, hidden)}
        </strong>
        <span className="text-muted block text-xs">
          Proventos por cota dos últimos 12 meses ÷ o retorno desejado. O método original usa 6%.
          {currency === "BRL" && cdi !== null && ` O CDI está em ${formatShare(cdi)} ao ano.`}
        </span>
      </p>
      {basis && <p className="text-warn-ink text-xs font-medium">{basis}</p>}
      <p className="text-muted text-xs">
        Um provento extraordinário no período deixa o teto mais alto do que deveria.
      </p>
    </div>
  );
}

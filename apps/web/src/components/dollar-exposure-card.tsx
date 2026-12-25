"use client";

import { useCallback, useState } from "react";

import { PercentInput } from "@/components/number-input";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { FIELD, LABEL } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { dollarEffect, dollarExposure } from "@/lib/dollar-exposure";
import { isRate } from "@/lib/decimal";
import { formatMoney, formatShare } from "@/lib/format";
import { CARD } from "./ui";

/**
 * Quanto do patrimônio está em dólar e o que mudaria se o dólar variasse (simulação, não
 * previsão). Só os investimentos em dólar entram, pela PTAX de venda mais recente.
 */
export function DollarExposureCard({
  brl,
  usd,
  hidden,
}: {
  /** Patrimônio líquido em reais dos investimentos. */
  brl: string;
  /** Patrimônio líquido em dólares dos investimentos. */
  usd: string;
  hidden: boolean;
}) {
  const load = useCallback(() => api.getPtax(), []);
  const { state, reload } = useResource(load);
  const [variation, setVariation] = useState("10");

  if (state.kind === "error")
    return (
      <section className="bg-surface rounded-2xl p-5 sm:p-6">
        <LoadError message={state.message} onRetry={reload} />
      </section>
    );
  const rate = state.kind === "ready" ? state.data.rate : null;
  const valid = rate !== null && isRate(rate);
  const found = valid ? dollarExposure(brl, usd, rate) : null;
  const effect = found ? dollarEffect(found.exposure, variation) : null;

  return (
    <section id="dolar" aria-labelledby="dolar-titulo" className={`${CARD} scroll-mt-24`}>
      <div>
        <h2 id="dolar-titulo" className="font-display text-lg font-semibold">
          Exposição ao dólar
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Quanto dos seus investimentos está em dólar, pela cotação PTAX de venda mais recente. É
          uma simulação para você pensar no risco, não uma previsão. Contas em dólar não entram.
        </p>
      </div>
      {state.kind === "loading" && <p className="text-muted text-sm">Buscando a cotação…</p>}
      {state.kind === "ready" && !found && (
        <p className="text-muted text-sm">
          Sem cotação do dólar agora, então não dá para converter. Tente de novo mais tarde.
        </p>
      )}
      {found && rate && (
        <>
          <p className="text-sm">
            <span className="font-semibold tabular-nums">
              {formatMoney(found.exposure, "BRL", hidden)}
            </span>{" "}
            em dólar
            {found.share !== null && !hidden && (
              <>
                , <span className="tabular-nums">{formatShare(found.share)}</span> dos seus
                investimentos
              </>
            )}
            . Dólar a <span className="tabular-nums">R$ {rate.replace(".", ",")}</span>.
          </p>
          <label className={LABEL}>
            E se o dólar variar (%)
            <PercentInput
              allowNegative
              value={variation}
              onChange={(event) => setVariation(event.target.value)}
              aria-invalid={effect === null || undefined}
              className={`${FIELD} w-full sm:max-w-40`}
            />
            {effect === null && (
              <span className="text-loss text-xs">Use um número de -90 a 200.</span>
            )}
          </label>
          {effect !== null && (
            <p className="text-sm">
              Seu patrimônio em reais ficaria{" "}
              {hidden ? (
                formatMoney(effect, "BRL", true)
              ) : (
                <SignedMoney
                  amount={effect}
                  currency="BRL"
                  hidden={false}
                  gainLabel="a mais"
                  lossLabel="a menos"
                />
              )}
              .
            </p>
          )}
        </>
      )}
    </section>
  );
}

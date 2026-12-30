"use client";

import { TermHint } from "@/components/term-hint";
import Link from "next/link";

import {
  buyRecommendations,
  heldBackByLimit,
  type ClassGap,
  type Recommendation,
} from "@/lib/analysis";
import type { Position } from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import { PLAN_HREF } from "@/lib/buy-link";
import type { Limits } from "@/lib/concentration";
import { NotAdvice } from "@/components/not-advice";
import { count } from "@/lib/plural";

import { Tags } from "./tags";
import { BTN_LINK, CARD } from "@/components/ui";

/**
 * O que comprar para rebalancear: ativos abaixo da meta deles na classe, que não passaram do
 * preço teto nem do limite por ativo, pelo que falta em dinheiro. "Planejar aporte" divide
 * um valor.
 */
export function RecommendationsCard({
  positions,
  classes,
  hidden,
  quotes,
  limits,
  only,
}: {
  positions: Position[];
  classes: readonly ClassGap[];
  hidden: boolean;
  quotes: boolean;
  limits: Limits;
  /** Busca por ativo: mostra só estes códigos; a conta segue sobre a classe inteira. */
  only?: ReadonlySet<string>;
}) {
  const shown = (ticker: string) => only === undefined || only.has(ticker);
  const rows = buyRecommendations(positions, classes, limits).filter((row) => shown(row.ticker));
  const heldBack = heldBackByLimit(positions, classes, limits).filter(shown);
  const hasTargets = positions.some((p) => p.target_pct !== null);
  return (
    <section aria-labelledby="recomendacao" className={CARD}>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <div className="flex items-center gap-1.5">
            <h2 id="recomendacao" className="font-display text-lg font-semibold">
              Comprar para rebalancear
            </h2>
            <TermHint term="Rebalancear" className="text-muted" />
          </div>
          <p className="text-muted text-sm">
            Abaixo da meta na classe, sem passar do preço teto nem do limite por ativo, pelo que
            falta. Como no plano de aporte, classe que já chegou à meta fica de fora.
          </p>
        </div>
        <Link href={PLAN_HREF} className={BTN_LINK}>
          Planejar aporte
        </Link>
      </div>
      {hasTargets && !quotes && (
        <p className="text-muted text-xs">
          Sem as cotações ligadas, o preço teto não é conferido: um ativo acima dele pode aparecer.
        </p>
      )}
      {!hasTargets ? (
        <p className="text-muted text-sm">
          Defina as metas dos ativos em Posições → Balanceamento para ver a recomendação.
        </p>
      ) : rows.length === 0 ? (
        <p className="text-muted text-sm">
          {only === undefined
            ? "Nenhum ativo abaixo da meta e dentro do preço teto agora."
            : "Nenhum ativo da busca está abaixo da meta e dentro do preço teto agora."}
        </p>
      ) : (
        <>
          <Suggestion rows={rows} hidden={hidden} />
          <details>
            <summary className="text-brand focus-visible:outline-brand cursor-pointer rounded text-sm font-semibold focus-visible:outline-2">
              Ver {rows.length === 1 ? "o ativo" : `os ${rows.length} ativos`} abaixo da meta
            </summary>
            <ol className="divide-line flex flex-col divide-y" aria-label="Recomendação de compra">
              {rows.map((row, index) => (
                <li
                  key={row.ticker}
                  className="flex flex-wrap items-center justify-between gap-2 py-3"
                >
                  <span className="flex items-center gap-3">
                    <span className="text-muted w-5 text-sm tabular-nums">{index + 1}º</span>
                    <span className="font-semibold">{row.ticker}</span>
                    <Tags tags={row.tags} />
                  </span>
                  <span className="text-brand text-sm font-semibold tabular-nums">
                    faltam {formatMoney(row.missing, row.currency, hidden)}
                  </span>
                </li>
              ))}
            </ol>
          </details>
        </>
      )}
      {heldBack.length > 0 && (
        <p role="note" className="text-warn-ink text-sm">
          {count(heldBack.length, "ativo ficou", "ativos ficaram")} de fora por passar do limite por
          ativo ({limits.asset}%): {heldBack.join(", ")}.
        </p>
      )}
      <NotAdvice />
    </section>
  );
}

/** A sugestão antes da lista: em quem falta mais, quem vem depois e quanto falta ao todo. */
function Suggestion({ rows, hidden }: { rows: Recommendation[]; hidden: boolean }) {
  const [first, ...rest] = rows;
  const next = rest.slice(0, 2).map((row) => row.ticker);
  const totals = (["BRL", "USD"] as const).flatMap((currency) => {
    const missing = rows.filter((row) => row.currency === currency).map((row) => row.missing);
    return missing.length > 0 ? [formatMoney(sumMoney(missing), currency, hidden)] : [];
  });
  return (
    <div className="bg-mist flex flex-col gap-1 rounded-xl p-4">
      <p className="text-muted text-sm">Mais longe da meta</p>
      <p className="font-display text-2xl font-semibold">{first.ticker}</p>
      <p className="text-sm tabular-nums">
        Faltam {formatMoney(first.missing, first.currency, hidden)}
        {next.length > 0 && `; depois, ${next.join(" e ")}`}.
      </p>
      {rest.length > 0 && (
        <p className="text-muted text-xs tabular-nums">
          Para pôr todos na meta: {totals.join(" e ")}.
        </p>
      )}
    </div>
  );
}

"use client";

import { TermHint } from "@/components/term-hint";
import Link from "next/link";

import { buyRecommendations, type ClassGap } from "@/lib/analysis";
import type { Position } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { PLAN_HREF } from "@/lib/buy-link";

import { Tags } from "./tags";
import { BTN_LINK } from "@/components/ui";

/**
 * O que comprar para rebalancear: ativos abaixo da meta deles na classe e que não
 * passaram do preço teto, pelo que falta em dinheiro. "Planejar aporte" divide um valor.
 */
export function RecommendationsCard({
  positions,
  classes,
  hidden,
  quotes,
}: {
  positions: Position[];
  classes: readonly ClassGap[];
  hidden: boolean;
  quotes: boolean;
}) {
  const rows = buyRecommendations(positions, classes);
  const hasTargets = positions.some((p) => p.target_pct !== null);
  return (
    <section
      aria-labelledby="recomendacao"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <div className="flex items-center gap-1.5">
            <h2 id="recomendacao" className="font-display text-lg font-semibold">
              Comprar para rebalancear
            </h2>
            <TermHint term="Rebalancear" className="text-muted" />
          </div>
          <p className="text-muted text-sm">
            Abaixo da meta na classe e sem passar do preço teto, pelo que falta. Como no plano de
            aporte, classe que já chegou à meta fica de fora.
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
          Nenhum ativo abaixo da meta e dentro do preço teto agora.
        </p>
      ) : (
        <ol className="divide-line flex flex-col divide-y" aria-label="Recomendação de compra">
          {rows.map((row, index) => (
            <li key={row.ticker} className="flex flex-wrap items-center justify-between gap-2 py-3">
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
      )}
    </section>
  );
}

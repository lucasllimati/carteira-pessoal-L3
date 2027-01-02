"use client";

import Link from "next/link";

import type { Alert } from "@/lib/alerts";
import {
  buyRecommendations,
  type ClassGap,
  heldBackByLimit,
  homeOpportunities,
} from "@/lib/analysis";
import type { Limits } from "@/lib/concentration";
import type { Position, WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, formatShare, isNegative } from "@/lib/format";
import { PLAN_HREF } from "@/lib/buy-link";
import { count } from "@/lib/plural";
import { NotAdvice } from "./not-advice";
import { StaleQuoteNote } from "./stale-quotes";
import { BTN_LINK, CARD } from "./ui";

const TOP = 5;
/** Dentro do cartão "O que fazer agora": sem moldura, e o título só para leitor de tela. */
const EMBEDDED = "flex flex-col gap-4";

function CardHeader({
  id,
  title,
  href,
  action,
  embedded,
}: {
  id: string;
  title: string;
  href: string;
  action: string;
  embedded: boolean;
}) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      {embedded ? (
        <h3 id={id} className="font-semibold">
          {title}
        </h3>
      ) : (
        <h2 id={id} className="font-display text-lg font-semibold">
          {title}
        </h2>
      )}
      <Link href={href} className={`${BTN_LINK} whitespace-nowrap`}>
        {action}
      </Link>
    </div>
  );
}

const unsigned = (value: string) => formatPercent(value.replace("-", "")).replace("+", "");

/**
 * Até 5 oportunidades: só quem está abaixo do preço médio ou do teto (abaixo do teto
 * primeiro), com as duas distâncias, o peso na carteira e um aviso quando o ativo já
 * passou do limite por ativo (comprar mais aumenta a concentração).
 */
export function TopOpportunitiesCard({
  positions,
  watch,
  currency,
  hidden,
  quotes,
  limits,
  embedded = false,
}: {
  positions: Position[];
  watch: WatchItem[];
  /** `null` = as duas moedas; cada linha mostra a sua. */
  currency: CurrencyCode | null;
  hidden: boolean;
  quotes: boolean;
  limits: Limits;
  embedded?: boolean;
}) {
  const rows = homeOpportunities(
    positions,
    watch.filter((w) => currency === null || w.currency === currency),
    limits,
  ).slice(0, TOP);
  return (
    <section aria-labelledby="painel-oportunidades" className={embedded ? EMBEDDED : CARD}>
      <CardHeader
        id="painel-oportunidades"
        title="Oportunidades"
        href="/analise/oportunidades"
        action="Ver análise"
        embedded={embedded}
      />
      {!quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para comparar com o preço de hoje.</p>
      ) : rows.length === 0 ? (
        <p className="text-muted text-sm">Nada abaixo do preço médio ou do preço teto agora.</p>
      ) : (
        <ul className="divide-line -my-2 divide-y text-sm">
          {rows.map((row) => (
            <li key={`${row.source}-${row.ticker}`} className="flex flex-col gap-0.5 py-3">
              <span className="flex items-baseline gap-3">
                <span className="flex-1 font-semibold">
                  {row.ticker}
                  {row.source === "acompanhamento" && (
                    <span className="text-muted ml-1.5 text-xs font-normal">acompanhando</span>
                  )}
                </span>
                <span className="text-muted tabular-nums">
                  {formatMoney(row.price, row.currency, hidden)}
                </span>
              </span>
              <span className="text-muted text-xs tabular-nums">
                {[
                  row.vsAverage !== null &&
                    `${unsigned(row.vsAverage)} ${isNegative(row.vsAverage) ? "abaixo" : "acima"} do preço médio`,
                  row.ceilingGap !== null &&
                    `${unsigned(row.ceilingGap)} ${isNegative(row.ceilingGap) ? "acima" : "abaixo"} do teto`,
                  row.weight !== null && `pesa ${formatShare(row.weight, hidden)}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <StaleQuoteNote quotedOn={row.quotedOn} />
              {row.overLimit && (
                <span className="text-warn-ink text-xs font-medium">
                  ⚠ Já passou do seu limite por ativo: comprar mais concentra a carteira.
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {quotes && rows.length > 0 && <NotAdvice />}
    </section>
  );
}

/**
 * Os 5 primeiros de "Comprar para rebalancear" (abaixo da meta, dentro do teto e do limite
 * por ativo).
 */
export function TopRecommendationsCard({
  positions,
  classes,
  hidden,
  limits,
  embedded = false,
}: {
  positions: Position[];
  classes: readonly ClassGap[];
  hidden: boolean;
  limits: Limits;
  embedded?: boolean;
}) {
  const rows = buyRecommendations(positions, classes, limits).slice(0, TOP);
  const heldBack = heldBackByLimit(positions, classes, limits);
  const hasTargets = positions.some((p) => p.target_pct !== null);
  return (
    <section aria-labelledby="painel-comprar" className={embedded ? EMBEDDED : CARD}>
      <CardHeader
        id="painel-comprar"
        title="Comprar para rebalancear"
        href={PLAN_HREF}
        action="Registrar aporte do mês"
        embedded={embedded}
      />
      {!hasTargets ? (
        <p className="text-muted text-sm">
          Defina o peso-alvo dos ativos em Posições para ver o que falta comprar.
        </p>
      ) : rows.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhum ativo abaixo da meta, dentro do teto e numa classe que ainda falta completar.
        </p>
      ) : (
        <>
          <ol className="divide-line -my-2 divide-y text-sm">
            {rows.map((row, index) => (
              <li key={row.ticker} className="flex items-center gap-3 py-2">
                <span className="text-muted w-5 tabular-nums">{index + 1}º</span>
                <span className="flex-1 font-semibold">{row.ticker}</span>
                <span className="text-brand font-semibold tabular-nums">
                  faltam {formatMoney(row.missing, row.currency, hidden)}
                </span>
              </li>
            ))}
          </ol>
        </>
      )}
      {heldBack.length > 0 && (
        <p role="note" className="text-warn-ink text-xs font-medium">
          {count(heldBack.length, "ativo ficou", "ativos ficaram")} de fora por passar do limite por
          ativo: {heldBack.join(", ")}.
        </p>
      )}
      {hasTargets && <NotAdvice />}
    </section>
  );
}

const ALERT: Record<
  Alert["kind"],
  { text: (count: number) => string; href: string; action: string }
> = {
  class_targets: {
    text: () => "Defina quanto quer em cada classe para o app dizer onde aportar.",
    href: "/carteira",
    action: "Definir pesos-alvo",
  },
  ticker_targets: {
    text: () => "As classes já têm peso-alvo; defina também o dos ativos dentro delas.",
    href: "/carteira",
    action: "Peso-alvo dos ativos",
  },
  ticker_targets_sum: {
    text: (n) =>
      `Os pesos-alvo dos ativos de ${count(n, "classe")} não somam 100%: até você ajustar, valem na proporção.`,
    href: "/carteira",
    action: "Ajustar",
  },
  concentration: {
    text: (n) =>
      `${count(n, "ativo ou classe", "ativos ou classes")} acima do seu limite de concentração.`,
    href: "/analise/risco#concentracao",
    action: "Ver",
  },
  off_target: {
    text: (n) =>
      `${count(n, "classe se afastou", "classes se afastaram")} da meta mais do que você combinou.`,
    href: "/analise/risco#rebalancear",
    action: "Ver",
  },
  rebalance_due: {
    text: () => "Chegou a data que você marcou para revisar a carteira.",
    href: "/analise/risco#rebalancear",
    action: "Revisar",
  },
  cost_pending: {
    text: (n) =>
      `${count(n, "ativo")} com bonificação ou subscrição sem custo: o preço médio está menor.`,
    href: "/lancamentos#eventos",
    action: "Informar custo",
  },
  above_ceiling: {
    text: (n) => `${count(n, "ativo")} da carteira acima do seu preço teto.`,
    href: "/analise/oportunidades",
    action: "Ver",
  },
  price_alert: {
    text: (n) => `${count(n, "alerta")} de preço: o valor que você marcou chegou.`,
    href: "/analise/grafico#alertas",
    action: "Ver",
  },
  watch_below_ceiling: {
    text: (n) => `${count(n, "ativo")} da lista de acompanhamento abaixo do preço teto.`,
    href: "/analise/oportunidades",
    action: "Ver",
  },
  watch_below_book: {
    text: (n) =>
      `${count(n, "ativo")} da lista de acompanhamento no P/VP máximo que você definiu, ou abaixo.`,
    href: "/analise/oportunidades#acompanhar",
    action: "Ver",
  },
};

/** O que pede uma ação agora; sem nada pendente, diz que está tudo em dia. */
export function AlertsCard({ alerts, embedded = false }: { alerts: Alert[]; embedded?: boolean }) {
  return (
    <section aria-labelledby="painel-avisos" className={embedded ? EMBEDDED : CARD}>
      {embedded ? (
        <h3 id="painel-avisos" className="sr-only">
          A fazer
        </h3>
      ) : (
        <h2 id="painel-avisos" className="font-display text-lg font-semibold">
          Para fazer
        </h2>
      )}
      {alerts.length === 0 ? (
        <p className="text-muted text-sm">
          Nada pendente nos investimentos: pesos-alvo definidos e preços dentro do combinado.
          Faturas e DARF aparecem nos avisos do topo e na Agenda.
        </p>
      ) : (
        <ul className="flex flex-col gap-2 text-sm">
          {alerts.map((alert) => (
            <li
              key={alert.kind}
              className="bg-mist/60 flex flex-wrap items-center justify-between gap-x-3 rounded-xl px-3 py-2.5"
            >
              <span className="min-w-48 flex-1">{ALERT[alert.kind].text(alert.count)}</span>
              <Link href={ALERT[alert.kind].href} className={`${BTN_LINK} shrink-0`}>
                {ALERT[alert.kind].action}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

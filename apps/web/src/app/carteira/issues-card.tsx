"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { assetHref } from "@/components/asset-link";
import { ChevronRightIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { RevealGate } from "@/components/reveal-gate";
import { TradeForm } from "@/components/trade-form";
import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { PortfolioIssue, TradeItem } from "@/lib/api";
import { formatDate, formatPrice, formatQuantity } from "@/lib/format";
import { describeIssue, groupByAsset, issueKey, kindSummary } from "@/lib/issues";
import { whenFree } from "@/lib/when-free";
import { Pulse } from "@/components/card";

const LINK =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center rounded-sm text-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2";

const SHOWN = 5;

/**
 * Central de inconsistências (topo de Posições e de Compras e vendas), recolhida numa linha
 * só, que se abre: uma linha por ativo com o resumo dos avisos ("12 proventos não batem, custo a informar") que leva à
 * tela do ativo, onde cada aviso é explicado e a linha do histórico vem destacada. Mostra
 * os 5 ativos mais graves e "ver mais" para o resto. A troca de código se resolve aqui
 * mesmo ("Juntar histórico", ADR 0013). Sem nada a corrigir, some. O preço fora da curva
 * só aparece com as cotações ligadas.
 */
export function IssuesCard({ onFixed }: { onFixed?: () => Promise<void> } = {}) {
  const { quotes, refresh } = usePortfolio();
  const load = useCallback(() => whenFree(() => api.getPortfolioIssues(quotes)), [quotes]);
  const issues = useResource(load);
  const [open, setOpen] = useState<PortfolioIssue | null>(null);
  const [all, setAll] = useState(false);

  const fixed = async () => {
    await Promise.all([issues.reload(), refresh(), onFixed?.()]);
  };

  if (issues.state.kind === "loading") return null;
  if (issues.state.kind === "error") {
    return <LoadError message={issues.state.message} onRetry={issues.reload} />;
  }
  const items = issues.state.data.items;
  const confirmed = issues.state.data.confirmed ?? 0;
  const undo = async () => {
    await api.clearIssueConfirmations();
    await fixed();
  };
  if (items.length === 0) {
    if (confirmed === 0) return null;
    return (
      <p className="text-muted text-sm">
        {confirmed === 1 ? "1 aviso confirmado" : `${confirmed} avisos confirmados`} por você.{" "}
        <button type="button" onClick={undo} className={LINK}>
          Mostrar de novo
        </button>
      </p>
    );
  }
  const groups = groupByAsset(items);
  const shown = all ? groups : groups.slice(0, SHOWN);

  return (
    <section aria-labelledby="inconsistencias" className="bg-warn-bg text-warn-ink rounded-2xl">
      <details className="group">
        <summary className="focus-visible:outline-brand flex min-h-14 cursor-pointer list-none items-center gap-3 rounded-2xl px-4 py-3 before:hidden! focus-visible:outline-2 sm:px-5">
          <span className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-3">
            <h2 id="inconsistencias" className="font-display text-lg font-semibold">
              {groups.length === 1
                ? "1 ativo para conferir"
                : `${groups.length} ativos para conferir`}
            </h2>
            <span className="block text-sm">
              {items.length === 1 ? "1 aviso" : `${items.length} avisos`}
            </span>
          </span>
          <ChevronRightIcon className="size-5 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
        </summary>
        <div className="flex flex-col gap-3 px-4 pb-4 sm:px-5 sm:pb-5">
          <p className="text-sm">
            Abra o ativo para ver e corrigir.
            {!issues.state.data.prices_checked && " Ligue as cotações para conferir os preços."}
            {confirmed > 0 && (
              <>
                {" "}
                {confirmed === 1
                  ? "1 confirmado por você"
                  : `${confirmed} confirmados por você`}:{" "}
                <button type="button" onClick={undo} className={LINK}>
                  mostrar de novo
                </button>
                .
              </>
            )}
          </p>
          <ul className="bg-surface text-ink divide-line flex flex-col divide-y rounded-xl">
            {shown.map((group) => {
              const change = group.items.find((issue) => issue.kind === "ticker_change");
              return (
                <li
                  key={group.ticker}
                  className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2"
                >
                  <Link
                    href={`${assetHref(group.ticker)}#conferir`}
                    className="focus-visible:outline-brand group flex min-h-11 min-w-0 flex-1 basis-56 flex-col justify-center rounded-sm focus-visible:outline-2"
                  >
                    <span className="font-semibold group-hover:underline">{group.ticker}</span>
                    <span className="text-muted text-sm">
                      {group.kinds.map((k) => kindSummary(k.kind, k.count)).join(", ")}
                    </span>
                  </Link>
                  {change && (
                    <button type="button" onClick={() => setOpen(change)} className={LINK}>
                      Juntar histórico
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {groups.length > SHOWN && (
            <button
              type="button"
              aria-expanded={all}
              onClick={() => setAll((value) => !value)}
              className={`${LINK} self-start`}
            >
              {all ? "Mostrar menos" : `Ver mais ${groups.length - SHOWN} ativos`}
            </button>
          )}
        </div>
      </details>
      <Modal
        open={open !== null}
        onClose={() => setOpen(null)}
        title={open ? `${open.ticker}: ${describeIssue(open).title}` : ""}
        wide
      >
        {open && (
          <TickerChange
            key={issueKey(open)}
            issue={open}
            onFixed={async () => {
              setOpen(null);
              await fixed();
            }}
          />
        )}
      </Modal>
    </section>
  );
}

/** Troca de código: juntar o histórico ou corrigir a compra que entrou sem custo. */
export function TickerChange({
  issue,
  onFixed,
}: {
  issue: PortfolioIssue;
  onFixed: () => Promise<void>;
}) {
  const { hidden } = usePortfolio();
  const trades = useResource(api.listTrades);
  const [editing, setEditing] = useState<TradeItem | null>(null);
  const text = describeIssue(issue, hidden);
  const tickers = issue.other ? [issue.other, issue.ticker] : [issue.ticker];

  if (editing) {
    return (
      <div className="flex flex-col gap-3">
        <button type="button" onClick={() => setEditing(null)} className={`${LINK} self-start`}>
          Voltar para a lista
        </button>
        <RevealGate hidden={hidden}>
          <TradeForm
            trade={editing}
            trades={trades.state.kind === "ready" ? trades.state.data : undefined}
            onSaved={onFixed}
            onDeleted={onFixed}
          />
        </RevealGate>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted text-sm">{text.detail}</p>
      {issue.other && <JoinTickers old={issue.other} next={issue.ticker} onJoined={onFixed} />}
      {trades.state.kind === "loading" && (
        <Pulse label="Carregando os lançamentos…" className="bg-mist h-40 rounded-xl" />
      )}
      {trades.state.kind === "error" && (
        <LoadError message={trades.state.message} onRetry={trades.reload} />
      )}
      {trades.state.kind === "ready" && (
        <TradeList
          trades={trades.state.data
            .filter((t) => tickers.includes(t.ticker))
            .sort(
              (a, b) =>
                Number(b.id === issue.trade_id) - Number(a.id === issue.trade_id) ||
                b.trade_date.localeCompare(a.trade_date),
            )}
          flagged={issue.trade_id}
          hidden={hidden}
          onEdit={setEditing}
        />
      )}
    </div>
  );
}

function TradeList({
  trades,
  flagged,
  hidden,
  onEdit,
}: {
  trades: TradeItem[];
  flagged: string | null;
  hidden: boolean;
  onEdit: (trade: TradeItem) => void;
}) {
  if (trades.length === 0) {
    return (
      <p className="text-muted text-sm">
        Nenhuma compra ou venda deste ativo: a posição veio de um evento (bonificação, subscrição).
        Confira em{" "}
        <Link href="/lancamentos#eventos" className="text-brand font-semibold underline">
          Lançamentos
        </Link>
        .
      </p>
    );
  }
  return (
    <ul className="flex flex-col gap-2">
      {trades.map((trade) => {
        const wrong = trade.id === flagged;
        return (
          <li
            key={trade.id}
            className={`flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-xl px-4 py-2 text-sm ${wrong ? "bg-warn-bg text-warn-ink" : "border-line border"}`}
          >
            <span className="tabular-nums">
              <span className="font-semibold">{trade.ticker}</span> · {formatDate(trade.trade_date)}{" "}
              · {trade.side === "buy" ? "compra" : "venda"} de{" "}
              {formatQuantity(trade.quantity, hidden)} a{" "}
              {hidden ? "••••" : formatPrice(trade.unit_price, trade.currency)}
              {wrong && <span className="ml-2 font-semibold">← este parece errado</span>}
            </span>
            <button type="button" onClick={() => onEdit(trade)} className={LINK}>
              Corrigir
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function JoinTickers({
  old,
  next,
  onJoined,
}: {
  old: string;
  next: string;
  onJoined: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const join = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.addTickerAlias(old, next);
      await onJoined();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Não deu para juntar agora.");
      setBusy(false);
    }
  };
  return (
    <div className="border-line flex flex-col gap-3 rounded-xl border p-4">
      <p className="text-sm">
        Juntar faz {old} e {next} serem o mesmo ativo em todas as suas carteiras: os lançamentos,
        eventos e proventos de {old} passam a valer para {next}. Dá para desfazer em Posições →
        Cadastro dos ativos → Códigos que mudaram.
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void join()} disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Juntando…" : `Juntar: ${old} agora é ${next}`}
        </button>
        <Link href="/cadastro" className={BTN_SECONDARY}>
          Ver os códigos que mudaram
        </Link>
      </div>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { assetHref } from "@/components/asset-link";
import { LoadError } from "@/components/load-error";
import { AssetHistoryTable } from "./asset-history-table";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { RevealGate } from "@/components/reveal-gate";
import { TradeForm } from "@/components/trade-form";
import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { PortfolioIssue, TradeItem } from "@/lib/api";
import { formatDate, formatPrice, formatQuantity } from "@/lib/format";
import { describeIssue, issueKey, sortIssues } from "@/lib/issues";
import { whenFree } from "@/lib/when-free";
import { Pulse } from "@/components/card";

const LINK =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center rounded-sm text-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2";

/**
 * Central de inconsistências (topo de Posições e de Compras e vendas): o que deixa o preço médio ou o resultado
 * errado, com a correção ali mesmo. "Ver lançamentos" abre o histórico do ativo (tudo em
 * ordem, com a posição depois de cada passo), com a linha do problema destacada e
 * "Corrigir"; troca de código junta o histórico (ADR 0013). Sem nada
 * a corrigir, some. O preço fora da curva só aparece com as cotações ligadas.
 */
export function IssuesCard({
  onFixed,
  ticker,
}: {
  onFixed?: () => Promise<void>;
  /** Só as do ativo (a tela do ativo), inclusive a troca de código em que ele aparece. */
  ticker?: string;
} = {}) {
  const { quotes, refresh, hidden } = usePortfolio();
  const load = useCallback(() => whenFree(() => api.getPortfolioIssues(quotes)), [quotes]);
  const issues = useResource(load);
  const [open, setOpen] = useState<PortfolioIssue | null>(null);

  const fixed = async () => {
    await Promise.all([issues.reload(), refresh(), onFixed?.()]);
  };

  if (issues.state.kind === "loading") return null;
  if (issues.state.kind === "error") {
    return <LoadError message={issues.state.message} onRetry={issues.reload} />;
  }
  const items = sortIssues(issues.state.data.items).filter(
    (issue) => !ticker || issue.ticker === ticker || issue.other === ticker,
  );
  if (items.length === 0) return null;

  return (
    <section
      aria-labelledby="inconsistencias"
      className="bg-warn-bg text-warn-ink flex flex-col gap-3 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="inconsistencias" className="font-display text-lg font-semibold">
          {items.length === 1 ? "1 coisa para conferir" : `${items.length} coisas para conferir`}
        </h2>
        {!issues.state.data.prices_checked && (
          <p className="text-sm">Ligue as cotações para conferir também os preços lançados.</p>
        )}
      </div>
      <ul className="flex flex-col gap-2">
        {items.map((issue) => {
          const text = describeIssue(issue, hidden);
          return (
            <li
              key={issueKey(issue)}
              className="bg-surface text-ink flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-xl px-4 py-3"
            >
              <div className="min-w-0 flex-1 basis-64">
                <p className="font-semibold">
                  {issue.ticker} · {text.title}
                </p>
                <p className="text-muted text-sm">{text.detail}</p>
              </div>
              <div className="flex flex-wrap gap-x-4">
                {issue.kind === "cost_pending" && (
                  <Link href="/lancamentos#eventos" className={LINK}>
                    Informar custo
                  </Link>
                )}
                <button type="button" onClick={() => setOpen(issue)} className={LINK}>
                  {issue.kind === "ticker_change" ? "Juntar histórico" : "Ver lançamentos"}
                </button>
                {!ticker && (
                  <Link href={assetHref(issue.ticker)} className={LINK}>
                    Tudo do ativo
                  </Link>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <Modal
        open={open !== null}
        onClose={() => setOpen(null)}
        title={open ? `${open.ticker}: ${describeIssue(open).title}` : ""}
        wide
      >
        {open && (
          <IssueDetail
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

function IssueDetail({ issue, onFixed }: { issue: PortfolioIssue; onFixed: () => Promise<void> }) {
  const { hidden } = usePortfolio();
  const trades = useResource(api.listTrades);
  const [editing, setEditing] = useState<TradeItem | null>(null);
  const text = describeIssue(issue, hidden);
  const tickers =
    issue.kind === "ticker_change" && issue.other ? [issue.other, issue.ticker] : [issue.ticker];

  if (editing) {
    return (
      <div className="flex flex-col gap-3">
        <button type="button" onClick={() => setEditing(null)} className={`${LINK} self-start`}>
          Voltar para a lista
        </button>
        <RevealGate hidden={hidden}>
          <TradeForm trade={editing} onSaved={onFixed} />
        </RevealGate>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted max-w-prose text-sm">{text.detail}</p>
      {issue.kind === "ticker_change" && issue.other && (
        <JoinTickers old={issue.other} next={issue.ticker} onJoined={onFixed} />
      )}
      {issue.kind !== "ticker_change" && (
        <AssetHistoryTable
          ticker={issue.ticker}
          flagged={[issue.trade_id, issue.income_id].filter((id): id is string => id !== null)}
          hidden={hidden}
          onEditTrade={(id) => {
            if (trades.state.kind !== "ready") return;
            setEditing(trades.state.data.find((trade) => trade.id === id) ?? null);
          }}
        />
      )}
      {issue.kind === "ticker_change" && trades.state.kind === "loading" && (
        <Pulse label="Carregando as pendências…" className="bg-mist h-40 rounded-xl" />
      )}
      {trades.state.kind === "error" && (
        <LoadError message={trades.state.message} onRetry={trades.reload} />
      )}
      {issue.kind === "ticker_change" && trades.state.kind === "ready" && (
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

"use client";

import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { TableDownload } from "@/components/table-download";
import { TRADE_COLUMNS } from "@/lib/screen-tables";
import { flowsInReais } from "@/lib/in-reais";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { EventsSection } from "@/components/corporate-events";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { SheetDownload } from "@/components/sheet-download";
import { ShowMore } from "@/components/show-more";
import { EditedBadge } from "@/components/edited-badge";
import { RevealGate } from "@/components/reveal-gate";
import { TradeForm, PRIMARY } from "@/components/trade-form";
import { BTN_SECONDARY, CARD, ROW_LINK, ROW_QUIET } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import { type BuyPrefill, buyFromParams } from "@/lib/buy-link";
import * as api from "@/lib/api";
import type { CustomClass, MonthFlow, Position, TradeInput, TradeItem } from "@/lib/api";
import { tradeStats } from "@/lib/chart-stats";
import { lastBuy } from "@/lib/trade-repeat";
import { subtractMoney } from "@/lib/decimal";

import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonthLong,
  formatQuantity,
  toChartNumber,
} from "@/lib/format";
import {
  type BrokerFilter,
  brokerFilterFrom,
  brokerFilterValue,
  matchesBroker,
  usedBrokers,
} from "@/lib/brokers";
import { type TradeChange, tradeChange } from "@/lib/edit-effect";
import { currentMonth } from "@/lib/finance";
import {
  FLOW_PERIODS,
  flowColumns,
  type FlowPeriod,
  flowsIn,
  inTradePeriod,
  tradeYears,
} from "@/lib/trade-periods";
import { movedIn } from "@/lib/trade-breakdown";
import { Pulse } from "@/components/card";

import { IssuesCard } from "../carteira/issues-card";
import { BrokerBatch } from "./broker-batch";
import { EditEffect } from "./edit-effect";
import { ByKind, YearAgainst } from "./flow-views";
import { Segmented } from "@/components/segmented";

type Side = "all" | "buy" | "sell";
const FIRST = 20; // a primeira leva é curta: no celular cada linha é um cartão
const PAGE_SIZE = 40;
type Origin = "all" | "manual" | "import";

const SELECT =
  "border-line bg-surface focus-visible:outline-brand rounded-full border px-3 py-2 text-sm focus-visible:outline-2";

const loadHistory = () => api.getHistory();

export function EntriesView() {
  const { data, hidden, quotes, refresh, session } = usePortfolio();
  const trades = useResource(api.listTrades);
  const history = useResource(loadHistory);
  const [editing, setEditing] = useState<TradeItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [repeating, setRepeating] = useState<TradeItem | null>(null);
  // Compra já preenchida pela URL: a que faltou na importação (?novo=1&ativo=ITSA4) ou a
  // sugerida pelo plano de aporte (também qtd, preco e moeda; `lib/buy-link.ts`).
  const [prefill, setPrefill] = useState<BuyPrefill | null>(null);
  const latestBuy = trades.state.kind === "ready" ? lastBuy(trades.state.data) : null;

  // Atalho do botão "+" do celular: /lancamentos?novo=1 já abre o formulário.
  // Atalho do "+" do celular (?novo=1): abre o formulário, inclusive quando a página
  // já estava aberta (a URL muda sem remontar o componente).
  const params = useSearchParams();
  const router = useRouter();
  useEffect(() => {
    if (params.get("novo") === "1") {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reage à URL
      setPrefill(buyFromParams(params));
      setCreating(true);
      router.replace("/lancamentos", { scroll: false });
    }
  }, [params, router]);

  const [change, setChange] = useState<TradeChange | null>(null);
  // Cada mudança refaz a conferência do topo.
  const [revision, setRevision] = useState(0);

  async function reread() {
    await Promise.all([trades.reload(), history.reload()]);
  }

  async function saved(input?: TradeInput) {
    setChange(input ? tradeChange(editing, input) : null);
    setCreating(false);
    setEditing(null);
    setRepeating(null);
    setPrefill(null);
    await Promise.all([reread(), refresh()]);
    setRevision((n) => n + 1);
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Compras e vendas</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted">
          Todas as compras e vendas, de arquivos e lançadas à mão. Use para registrar o que não vem
          da B3, como a Nomad, e para corrigir algo.
        </p>
        <div className="flex flex-wrap gap-2">
          {latestBuy && (
            <button type="button" onClick={() => setRepeating(latestBuy)} className={BTN_SECONDARY}>
              Repetir última compra ({latestBuy.ticker})
            </button>
          )}
          <button type="button" onClick={() => setCreating(true)} className={PRIMARY}>
            Novo lançamento
          </button>
        </div>
      </div>

      {change && <EditEffect key={`${change.since}-${revision}`} change={change} />}
      <IssuesCard key={revision} onFixed={reread} />

      {history.state.kind === "loading" && (
        <Pulse
          label="Carregando o histórico…"
          className="bg-surface h-[46rem] rounded-2xl sm:h-[38rem]"
        />
      )}
      {history.state.kind === "error" && (
        <LoadError message={history.state.message} onRetry={history.reload} />
      )}
      {history.state.kind === "ready" && history.state.data.length > 0 && (
        <FlowsCard
          flows={history.state.data}
          trades={trades.state.kind === "ready" ? trades.state.data : []}
          positions={data?.positions ?? NONE}
          custom={data?.custom_classes ?? []}
          hidden={hidden}
        />
      )}

      {trades.state.kind === "loading" && (
        <Pulse label="Carregando os lançamentos…" className="bg-surface h-64 rounded-2xl" />
      )}
      {trades.state.kind === "error" && (
        <LoadError message={trades.state.message} onRetry={trades.reload} />
      )}
      {trades.state.kind === "ready" && (
        <Statement
          trades={trades.state.data}
          hidden={hidden}
          onEdit={setEditing}
          onRepeat={setRepeating}
          onChanged={() => saved()}
          onCreate={() => setCreating(true)}
        />
      )}

      <EventsSection
        auto={quotes}
        email={session.kind === "signed-in" ? session.account.email : ""}
        hidden={hidden}
        onChanged={async () => {
          await Promise.all([reread(), refresh()]);
          setRevision((n) => n + 1);
        }}
      />

      <Modal
        open={creating || editing !== null || repeating !== null}
        onClose={() => {
          setCreating(false);
          setEditing(null);
          setRepeating(null);
          setPrefill(null);
        }}
        title={
          editing
            ? `Editar ${editing.ticker}`
            : repeating
              ? `Repetir ${repeating.ticker}`
              : "Novo lançamento"
        }
      >
        <RevealGate
          key={
            editing?.id ??
            (repeating ? `repetir-${repeating.id}` : prefill ? `nova-${prefill.ticker}` : "novo")
          }
          hidden={hidden && (editing !== null || repeating !== null)}
        >
          {repeating && (
            <p className="bg-mist mb-4 rounded-xl p-3 text-sm">
              Nova compra igual à de {formatDate(repeating.trade_date)}, com a data de hoje. Confira
              o preço e os custos antes de salvar.
            </p>
          )}
          {!editing && !repeating && prefill?.quantity && (
            <p className="bg-mist mb-4 rounded-xl p-3 text-sm">
              Compra sugerida pelo plano de aporte, com a data de hoje. Confira a quantidade, o
              preço e os custos antes de salvar.
            </p>
          )}
          <TradeForm
            trade={editing}
            template={repeating}
            prefill={prefill}
            trades={trades.state.kind === "ready" ? trades.state.data : undefined}
            onSaved={saved}
          />
        </RevealGate>
      </Modal>
    </div>
  );
}

const NONE: Position[] = [];
type FlowLook = "mes" | "tipo" | "ano";

function FlowsCard({
  flows,
  trades,
  positions,
  custom,
  hidden,
}: {
  flows: MonthFlow[];
  trades: TradeItem[];
  positions: Position[];
  custom: CustomClass[];
  hidden: boolean;
}) {
  const [look, setLook] = useState<FlowLook>("mes");
  const currencies = useMemo(() => [...new Set(flows.map((f) => f.currency))], [flows]);
  const view = useMoneyView(currencies);
  const { currency, rate } = view;
  const [period, setPeriod] = useState<FlowPeriod>("12m");
  const all = rate ? flowsInReais(flows, rate) : flows.filter((f) => f.currency === currency);
  const months = flowsIn(all, period);
  const columns = flowColumns(months);
  const yearly = columns.length > 0 && columns[0].key.length === 4;
  const invested = all.at(-1)?.invested ?? "0.00";
  const stats = tradeStats(months);
  const firstMove = columns.find((c) => toChartNumber(c.bought) > 0 || toChartNumber(c.sold) > 0);
  const money = (value: string) => formatMoney(value, currency, hidden);
  const moved = useMemo(
    () => movedIn(trades, positions, currency, rate),
    [trades, positions, currency, rate],
  );

  return (
    <section aria-labelledby="aportes" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="aportes" className="font-display text-lg font-semibold">
            {look === "ano"
              ? "Este ano contra o anterior"
              : `Compras e vendas por ${look === "tipo" ? "tipo" : yearly ? "ano" : "mês"}`}
          </h2>
          {look === "mes" && (
            <p className="text-muted text-sm">
              Compras (com custos) acima da linha; vendas abaixo.
            </p>
          )}
          <p className="text-muted text-sm">
            Aplicado hoje, somando todo o período:{" "}
            <span className="text-ink font-semibold whitespace-nowrap tabular-nums">
              {money(invested)}
            </span>{" "}
            (custo do que você ainda tem)
          </p>
        </div>
        <div className="flex flex-wrap items-start gap-2">
          <MoneyFilter view={view} />
          <Segmented
            label="O que ver das compras e vendas"
            value={look}
            onChange={setLook}
            options={[
              { value: "mes", label: "Por mês" },
              { value: "tipo", label: "Por tipo" },
              { value: "ano", label: "Ano a ano" },
            ]}
          />
          {look !== "ano" && (
            <Segmented
              label="Período das compras e vendas"
              value={period}
              onChange={setPeriod}
              options={FLOW_PERIODS}
            />
          )}
        </div>
      </div>
      {look === "tipo" && (
        <ByKind
          months={months}
          moved={moved}
          positions={positions}
          custom={custom}
          currency={currency}
          hidden={hidden}
        />
      )}
      {look === "ano" && <YearAgainst moved={moved} currency={currency} hidden={hidden} />}
      {look === "mes" && stats && (
        <StatRow
          stats={[
            { label: "Comprado", value: money(stats.bought), note: "nos meses do gráfico" },
            { label: "Vendido", value: money(stats.sold), note: "nos meses do gráfico" },
            { label: "Compras menos vendas", value: money(stats.net), note: "só a bolsa" },
            {
              label: "Média líquida por mês",
              value: money(stats.netAverage),
              note: stats.months === 1 ? "em 1 mês" : `em ${stats.months} meses`,
            },
          ]}
        />
      )}
      {look === "mes" && (
        <ColumnChart
          hidden={hidden}
          extraNames={["Líquido"]}
          // A mesma base da "Média líquida por mês": desde o primeiro mês com movimento.
          footer={{
            total: [0, 1, 2],
            mean: yearly ? [] : [0, 1, 2],
            counts: (c) => c.key >= (firstMove?.key ?? ""),
          }}
          ariaLabel={`Compras e vendas por ${yearly ? "ano" : "mês"}, em ${currency === "BRL" ? "reais" : "dólares"}`}
          diverging
          series={[
            { name: "Compras", colorClass: "bg-series-1" },
            { name: "Vendas", colorClass: "bg-series-2" },
          ]}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={columns.map((m) => ({
            key: m.key,
            label: m.label,
            title: m.title,
            values: [toChartNumber(m.bought), toChartNumber(m.sold)],
            texts: [money(m.bought), money(m.sold)],
            extras: [money(subtractMoney(m.bought, m.sold))],
          }))}
        />
      )}
      <p className="text-sm">
        <Link
          href="/analise#mes-a-mes"
          className="text-brand focus-visible:outline-brand rounded-sm font-semibold hover:underline focus-visible:outline-2"
        >
          Ver o resumo do mês de cada ativo
        </Link>
      </p>
    </section>
  );
}

function Statement({
  trades,
  hidden,
  onEdit,
  onRepeat,
  onChanged,
  onCreate,
}: {
  trades: TradeItem[];
  hidden: boolean;
  onEdit: (trade: TradeItem) => void;
  onRepeat: (trade: TradeItem) => void;
  onChanged: () => Promise<void>;
  onCreate: () => void;
}) {
  const [query, setQuery] = useState("");
  const [side, setSide] = useState<Side>("all");
  const [origin, setOrigin] = useState<Origin>("all");
  const [broker, setBroker] = useState<BrokerFilter>({ kind: "all" });
  const [period, setPeriod] = useState("all");
  const [limit, setLimit] = useState(FIRST);
  const [batch, setBatch] = useState(false);

  if (trades.length === 0) {
    return (
      <section className="bg-surface rounded-2xl px-6 py-10 text-center">
        <h2 className="font-display text-xl font-semibold">Nenhum lançamento ainda</h2>
        <p className="text-muted mx-auto mt-2">
          Importe o Excel de Negociação da B3 ou lance a primeira compra à mão.
        </p>
        <div className="mt-5 flex flex-wrap justify-center gap-3">
          <button type="button" onClick={onCreate} className={PRIMARY}>
            Novo lançamento
          </button>
          <Link href="/importar" className={BTN_SECONDARY}>
            Importar arquivo
          </Link>
        </div>
      </section>
    );
  }

  const term = query.trim().toUpperCase();
  const visible = trades.filter(
    (t) =>
      (!term || t.ticker.includes(term)) &&
      (side === "all" || t.side === side) &&
      (origin === "all" || t.source === origin) &&
      matchesBroker(t, broker) &&
      inTradePeriod(t.trade_date, period, currentMonth()),
  );
  const byMonth = new Map<string, TradeItem[]>();
  for (const trade of visible.slice(0, limit)) {
    const month = trade.trade_date.slice(0, 7);
    byMonth.set(month, [...(byMonth.get(month) ?? []), trade]);
  }

  return (
    <section aria-labelledby="extrato" className="flex flex-col gap-4">
      <details className="bg-surface rounded-2xl p-4 text-sm">
        <summary className="cursor-pointer font-semibold">Exportar ou editar na planilha</summary>
        <p className="text-muted mt-2 mb-3">
          Baixa todas as compras e vendas desta carteira; o Excel leva também os proventos, na
          segunda aba. Depois de editar, envie o arquivo em{" "}
          <Link href="/importar" className="text-ink font-medium underline underline-offset-4">
            Importar investimentos
          </Link>
          : você confere o antes e o depois antes de gravar.
        </p>
        <SheetDownload />
      </details>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="extrato" className="font-display text-xl font-semibold">
          Extrato
          <span className="text-muted ml-2 font-sans text-sm font-normal">
            {visible.length} de {trades.length}
          </span>
        </h2>
        <div className="flex flex-wrap gap-2">
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Buscar ativo"
            aria-label="Buscar ativo"
            className={`${SELECT} w-36`}
          />
          <select
            aria-label="Período"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className={SELECT}
          >
            <option value="all">Todo o período</option>
            <option value="6m">Últimos 6 meses</option>
            <option value="12m">Últimos 12 meses</option>
            {tradeYears(trades).map((year) => (
              <option key={year} value={year}>
                {year}
              </option>
            ))}
          </select>
          <select
            aria-label="Tipo"
            value={side}
            onChange={(e) => setSide(e.target.value as Side)}
            className={SELECT}
          >
            <option value="all">Compras e vendas</option>
            <option value="buy">Só compras</option>
            <option value="sell">Só vendas</option>
          </select>
          <select
            aria-label="Origem"
            value={origin}
            onChange={(e) => setOrigin(e.target.value as Origin)}
            className={SELECT}
          >
            <option value="all">Todas as origens</option>
            <option value="manual">Lançados à mão</option>
            <option value="import">Importados</option>
          </select>
          <select
            aria-label="Corretora"
            value={brokerFilterValue(broker)}
            onChange={(e) => setBroker(brokerFilterFrom(e.target.value))}
            className={SELECT}
          >
            <option value="all">Todas as corretoras</option>
            {usedBrokers(trades).map((name) => (
              <option key={name} value={brokerFilterValue({ kind: "one", name })}>
                {name}
              </option>
            ))}
            <option value="none">Sem corretora</option>
          </select>
          {visible.length > 0 && (
            <button type="button" onClick={() => setBatch(true)} className={BTN_SECONDARY}>
              Definir corretora
            </button>
          )}
          <TableDownload
            hidden={hidden}
            screen="compras-e-vendas"
            what="as compras e vendas da lista"
            columns={TRADE_COLUMNS}
            rows={visible}
          />
        </div>
      </div>
      {visible.length === 0 && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <p className="text-muted">Nada com esses filtros.</p>
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setSide("all");
              setOrigin("all");
              setBroker({ kind: "all" });
              setPeriod("all");
            }}
            className={BTN_SECONDARY}
          >
            Limpar filtros
          </button>
        </div>
      )}
      {[...byMonth.entries()].map(([month, items]) => (
        <div key={month} className="flex flex-col gap-2">
          <h3 className="text-muted px-1 text-sm font-medium first-letter:uppercase">
            {formatMonthLong(month)}
          </h3>
          <ul className="bg-surface divide-line divide-y overflow-hidden rounded-2xl">
            {items.map((trade) => (
              <TradeRow
                key={trade.id}
                trade={trade}
                hidden={hidden}
                onEdit={onEdit}
                onRepeat={onRepeat}
                onChanged={onChanged}
              />
            ))}
          </ul>
        </div>
      ))}
      {visible.length > limit && (
        <ShowMore
          remaining={visible.length - limit}
          onClick={() => setLimit((n) => n + PAGE_SIZE)}
        />
      )}
      <Modal open={batch} onClose={() => setBatch(false)} title="Definir corretora">
        <BrokerBatch
          trades={visible}
          all={trades}
          onSaved={async () => {
            setBatch(false);
            await onChanged();
          }}
        />
      </Modal>
    </section>
  );
}

function TradeRow({
  trade,
  hidden,
  onEdit,
  onRepeat,
  onChanged,
}: {
  trade: TradeItem;
  hidden: boolean;
  onEdit: (trade: TradeItem) => void;
  onRepeat: (trade: TradeItem) => void;
  onChanged: () => Promise<void>;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const buy = trade.side === "buy";

  async function remove() {
    setError(null);
    setBusy(true);
    try {
      await api.deleteTrade(trade.id);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível excluir.");
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 px-4 py-3.5 sm:flex-row sm:items-center sm:gap-4">
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <span
          className={`w-16 shrink-0 rounded-full px-2 py-0.5 text-center text-xs font-semibold ${
            buy ? "bg-series-1/15 text-brand" : "bg-series-2/15 text-accent-ink"
          }`}
        >
          {buy ? "Compra" : "Venda"}
        </span>
        <div className="min-w-0">
          <p className="font-semibold">
            {trade.ticker}
            <span className="text-muted ml-2 text-sm font-normal tabular-nums">
              {formatDate(trade.trade_date)}
            </span>
            {trade.institution && (
              <span className="bg-mist text-muted ml-2 inline-block rounded-full px-2 py-0.5 align-middle text-xs font-medium">
                <span className="sr-only">Corretora: </span>
                {trade.institution}
              </span>
            )}
          </p>
          <p className="text-muted truncate text-sm tabular-nums">
            {formatQuantity(trade.quantity, hidden)} ×{" "}
            {formatMoney(trade.unit_price, trade.currency, hidden)}
            {trade.source === "import"
              ? `, de ${trade.import_file_name ?? "arquivo importado"}`
              : ", lançado à mão"}
          </p>
          {trade.edited_at && <EditedBadge />}
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 sm:justify-end">
        <span className="font-semibold tabular-nums">
          {formatMoney(trade.total, trade.currency, hidden)}
        </span>
        {confirming ? (
          <span className="flex items-center gap-2 text-sm">
            <span className="text-muted">
              {trade.source === "import"
                ? "Excluir? Fica 30 dias na Lixeira. Depois, só importando o arquivo de novo e tocando em Trazer de volta."
                : "Excluir? Fica 30 dias na Lixeira."}
            </span>
            <button
              type="button"
              autoFocus
              disabled={busy}
              onClick={() => void remove()}
              aria-label={`Sim, excluir ${trade.ticker} de ${formatDate(trade.trade_date)}`}
              className="text-loss font-semibold hover:underline disabled:opacity-60"
            >
              Sim
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setConfirming(false)}
              aria-label={`Não excluir ${trade.ticker} de ${formatDate(trade.trade_date)}`}
              className="text-muted hover:underline"
            >
              Não
            </button>
          </span>
        ) : (
          <span className="flex items-center gap-1 text-sm">
            <button
              type="button"
              onClick={() => onEdit(trade)}
              aria-label={`Editar ${trade.ticker} de ${formatDate(trade.trade_date)}`}
              className={ROW_LINK}
            >
              Editar
            </button>
            <button
              type="button"
              onClick={() => onRepeat(trade)}
              aria-label={`Repetir ${trade.ticker} de ${formatDate(trade.trade_date)} com a data de hoje`}
              className={ROW_LINK}
            >
              Repetir
            </button>
            <button
              type="button"
              onClick={() => setConfirming(true)}
              aria-label={`Excluir ${trade.ticker} de ${formatDate(trade.trade_date)}`}
              className={ROW_QUIET}
            >
              Excluir
            </button>
          </span>
        )}
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm sm:basis-full">
          {error}
        </p>
      )}
    </li>
  );
}

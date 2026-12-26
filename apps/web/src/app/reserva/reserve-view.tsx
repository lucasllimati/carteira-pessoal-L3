"use client";

import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import Link from "next/link";
import { useMemo, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import { SignedMoney } from "@/components/finance";
import { HoldingDetail } from "@/components/holding-detail";
import { HoldingForm } from "@/components/holding-form";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { StaleBalances } from "@/components/stale-balances";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Holding, ReserveOverview } from "@/lib/api";
import { yieldStats } from "@/lib/chart-stats";
import { convertMoney, progressPercent, sumMoney } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  toChartNumber,
} from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { liquidReserve, monthsLabel, realSpending, reserveMonths } from "@/lib/insights";
import { BTN_ACCENT, BTN_PANEL, BTN_SECONDARY, CARD, TILE } from "@/components/ui";

const loadFinance = () => api.getFinanceSummary(currentMonth());

const MONTHS = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

export function ReserveView() {
  const { activePortfolio } = usePortfolio();
  // A reserva é dinheiro real: fica só na carteira principal (ADR 0009). Noutra carteira,
  // a tela não lista nem cadastra nada ali (o investimento sumiria das duas telas).
  if (activePortfolio && !activePortfolio.is_main) return <ReserveOnlyInMain />;
  return <MainReserveView />;
}

/** Aviso da reserva fora da principal, com o atalho para trocar de carteira. */
function ReserveOnlyInMain() {
  const { portfolios, switchPortfolio } = usePortfolio();
  const main = portfolios.find((item) => item.is_main);
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Reserva de emergência</h1>
      <section className={`${CARD} max-w-2xl`}>
        <h2 className="font-display text-lg font-semibold">A reserva fica na carteira principal</h2>
        <p className="text-muted text-sm">
          A reserva de emergência é dinheiro de verdade, então ela e a meta dela ficam só na
          carteira principal{main ? ` (${main.name})` : ""}, junto com o imposto de renda. As outras
          carteiras servem para acompanhar e simular.
        </p>
        {main && (
          <button
            type="button"
            onClick={() => void switchPortfolio(main.id)}
            className={`${BTN_SECONDARY} self-start`}
          >
            Usar a carteira principal
          </button>
        )}
      </section>
    </div>
  );
}

function MainReserveView() {
  const { hidden, refresh } = usePortfolio();
  const reserve = useResource(api.getReserve);
  const holdings = useResource(api.listHoldings);
  // Gasto médio real de Finanças: a mesma base da Visão geral (item 15). Sem Finanças, some.
  const finance = useResource(loadFinance);
  const [adding, setAdding] = useState(false);

  async function changed() {
    await Promise.all([reserve.reload(), holdings.reload(), refresh()]);
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Reserva de emergência</h1>
      {(reserve.state.kind === "loading" || holdings.state.kind === "loading") && (
        <div role="status" className="bg-surface h-56 animate-pulse rounded-[28px]">
          <span className="sr-only">Carregando a reserva…</span>
        </div>
      )}
      {reserve.state.kind === "error" && (
        <LoadError message={reserve.state.message} onRetry={reserve.reload} />
      )}
      {holdings.state.kind === "error" && (
        <LoadError message={holdings.state.message} onRetry={holdings.reload} />
      )}
      {reserve.state.kind === "ready" &&
        holdings.state.kind === "ready" &&
        (reserve.state.data.length === 0 ? (
          <EmptyReserve onAdd={() => setAdding(true)} />
        ) : (
          <ReserveDashboard
            overviews={reserve.state.data}
            holdings={holdings.state.data.filter((h) => h.is_emergency_reserve && !h.closed)}
            spending={finance.state.kind === "ready" ? realSpending(finance.state.data) : null}
            hidden={hidden}
            onAdd={() => setAdding(true)}
            onChanged={changed}
          />
        ))}
      <Modal open={adding} onClose={() => setAdding(false)} title="Adicionar à reserva">
        <HoldingForm
          reserve
          onSaved={async () => {
            setAdding(false);
            await changed();
          }}
        />
      </Modal>
    </div>
  );
}

function EmptyReserve({ onAdd }: { onAdd: () => void }) {
  return (
    <section className="bg-panel text-on-panel rounded-[28px] px-6 py-10 sm:px-10">
      <h2 className="font-display max-w-xl text-3xl font-semibold text-balance">
        Separe a reserva de emergência do patrimônio
      </h2>
      <p className="text-on-panel-muted mt-4 max-w-prose">
        A reserva é o dinheiro para imprevistos, com liquidez diária (conta remunerada, CDB de
        liquidez, Tesouro Selic). Aqui ela fica fora do patrimônio e das metas, e você acompanha
        quanto rende e quantos meses de custo de vida ela cobre.
      </p>
      <div className="mt-6 flex flex-wrap gap-3">
        <button type="button" onClick={onAdd} className={BTN_ACCENT}>
          Cadastrar reserva
        </button>
        <Link href="/renda-fixa" className={BTN_PANEL}>
          Marcar um investimento que já existe
        </Link>
      </div>
    </section>
  );
}

/** Uma parte por moeda; com as duas, o total em reais vem em cima (ADR 0036). */
function ReserveDashboard({
  overviews,
  spending,
  hidden,
  ...rest
}: {
  overviews: ReserveOverview[];
  holdings: Holding[];
  spending: string | null;
  hidden: boolean;
  onAdd: () => void;
  onChanged: () => Promise<void>;
}) {
  const currencies = useMemo(() => overviews.map((o) => o.currency), [overviews]);
  const view = useMoneyView(currencies);
  const { rate } = view;
  const shown = overviews
    .filter((o) => view.all || o.currency === view.currency)
    .sort((a, b) => a.currency.localeCompare(b.currency));
  const inReais = (o: ReserveOverview, value: string) =>
    o.currency === "USD" && rate ? convertMoney(value, rate) : value;
  const months = rate
    ? reserveMonths(sumMoney(shown.map((o) => inReais(o, liquidReserve(o)))), spending)
    : null;
  return (
    <>
      <MoneyFilter view={view} />
      {rate && (
        <section aria-labelledby="reserva-total" className={CARD}>
          <h2 id="reserva-total" className="text-muted text-sm font-medium">
            Reserva inteira, em reais
          </h2>
          <p className="font-display text-3xl font-semibold tabular-nums">
            {formatMoney(sumMoney(shown.map((o) => inReais(o, o.current_value))), "BRL", hidden)}
          </p>
          {months !== null && (
            <p className="text-muted text-sm">
              Pelo seu gasto médio real em Finanças, o que tem resgate imediato cobre{" "}
              <strong className="text-ink">{hidden ? "•••••" : monthsLabel(months)}</strong>.
            </p>
          )}
        </section>
      )}
      {shown.map((overview) => (
        <CurrencyReserve
          key={overview.currency}
          overview={overview}
          titled={view.all}
          spending={overview.currency === "BRL" ? spending : null}
          hidden={hidden}
          {...rest}
        />
      ))}
    </>
  );
}

function CurrencyReserve({
  overview,
  titled,
  holdings,
  hidden,
  spending,
  onAdd,
  onChanged,
}: {
  overview: ReserveOverview;
  /** Com as duas moedas na tela, os títulos dizem qual é a desta parte. */
  titled: boolean;
  holdings: Holding[];
  spending: string | null;
  hidden: boolean;
  onAdd: () => void;
  onChanged: () => Promise<void>;
}) {
  const { currency } = overview;
  const suffix = titled ? (currency === "BRL" ? " em reais" : " em dólares") : "";
  const monthId = `rendimento-mes-${currency}`;
  const whereId = `onde-esta-${currency}`;
  const [editingGoal, setEditingGoal] = useState(false);
  const [selected, setSelected] = useState<Holding | null>(null);
  const money = (value: string) => formatMoney(value, currency, hidden);
  const items = holdings.filter((h) => h.currency === currency);
  const cdiOf = new Map(
    (overview.cdi?.holdings ?? []).map((item) => [item.holding_id, item.vs_cdi]),
  );
  // Só mostra a série "Perdeu" (abaixo do eixo) quando algum mês teve perda.
  const hasLoss = overview.monthly.some((month) => month.amount.startsWith("-"));
  const earned = yieldStats(overview.monthly);
  const knownMonths = new Set(overview.monthly.filter((m) => m.known).map((m) => m.month));

  return (
    <>
      <ReserveHero
        overview={overview}
        suffix={suffix}
        spending={spending}
        hidden={hidden}
        onGoal={() => setEditingGoal(true)}
      />
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile
          label={
            overview.last_known
              ? `Rendeu em ${formatMonthLong(overview.last_known.month)}`
              : "Rendeu no último mês"
          }
        >
          {overview.last_known ? (
            <>
              <SignedMoney
                amount={overview.last_known.amount}
                currency={currency}
                hidden={hidden}
              />
              {overview.last_known.pct !== null && (
                <span className="text-muted block text-xs tabular-nums">
                  {formatPercent(overview.last_known.pct, hidden)} no mês
                </span>
              )}
            </>
          ) : (
            <span className="text-muted text-sm">Informe o saldo para ver</span>
          )}
        </Tile>
        <Tile label="Rendeu em 12 meses">
          <SignedMoney amount={overview.yield_12_months} currency={currency} hidden={hidden} />
        </Tile>
        <Tile label="Rendimento total">
          <SignedMoney amount={overview.yield_total} currency={currency} hidden={hidden} />
        </Tile>
        <Tile label="Total aplicado">
          <span className="font-semibold tabular-nums">{money(overview.deposits)}</span>
        </Tile>
      </dl>

      <section aria-labelledby={monthId} className={CARD}>
        <div>
          <h2 id={monthId} className="font-display text-lg font-semibold">
            Rendimento por mês{suffix}
          </h2>
          <p className="text-muted text-sm">
            Vem dos saldos que você informa. Atualize uma vez por mês, pelo app do banco, para o
            gráfico não ficar com buracos.
          </p>
        </div>
        {earned && (
          <StatRow
            stats={[
              { label: "Somado no gráfico", value: money(earned.total) },
              {
                label: "Média por mês",
                value: money(earned.average),
                note: earned.known === 1 ? "1 mês com saldo" : `${earned.known} meses com saldo`,
              },
              {
                label: "Melhor mês",
                value: money(earned.best.amount),
                note: formatMonthLong(earned.best.key),
              },
              {
                label: "Meses sem saldo",
                value: String(earned.unknown),
                note: earned.unknown === 0 ? "nenhum buraco" : "informe para completar",
              },
            ]}
          />
        )}
        <ColumnChart
          hidden={hidden}
          compare
          ariaLabel={`Rendimento da reserva por mês, em ${currency === "BRL" ? "reais" : "dólares"}`}
          diverging={hasLoss}
          footer={{
            total: [0],
            mean: [0],
            unit: ["mês com saldo", "meses com saldo"],
            counts: (c) => knownMonths.has(c.key),
          }}
          series={
            hasLoss
              ? [
                  { name: "Rendeu", colorClass: "bg-series-1" },
                  { name: "Perdeu", colorClass: "bg-loss" },
                ]
              : [{ name: "Rendeu", colorClass: "bg-series-1" }]
          }
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={overview.monthly.map((month) => {
            const value = toChartNumber(month.amount);
            const text = month.known ? money(month.amount) : "sem saldo informado";
            return {
              key: month.month,
              label: formatMonth(month.month),
              title: formatMonthLong(month.month),
              values: [Math.max(value, 0), Math.max(-value, 0)],
              texts: [text, text],
            };
          })}
        />
      </section>

      <StaleBalances holdings={items} onOpen={setSelected} />

      <section aria-labelledby={whereId} className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id={whereId} className="font-display text-xl font-semibold">
            Onde está a reserva{suffix}
          </h2>
          <button type="button" onClick={onAdd} className={BTN_SECONDARY}>
            Adicionar à reserva
          </button>
        </div>
        {items.length === 0 ? (
          <p className="bg-surface text-muted rounded-2xl p-4 text-sm">
            Nenhum investimento marcado como reserva nesta moeda.
          </p>
        ) : (
          <ul className="bg-surface divide-line divide-y overflow-hidden rounded-2xl">
            {items.map((holding) => (
              <li key={holding.id} className="flex flex-wrap items-center gap-3 px-4 py-3.5">
                <span className="min-w-0 flex-1 basis-full sm:basis-0">
                  <span className="line-clamp-2 block font-semibold break-words">
                    {holding.name}
                  </span>
                  <span className="text-muted text-xs">
                    {holding.as_of
                      ? `saldo de ${formatDate(holding.as_of)}`
                      : "sem saldo informado"}
                    {(() => {
                      const year = cdiOf.get(holding.id)?.twelve_months;
                      if (!year?.pct_of_cdi || hidden) return null;
                      return ` · ${formatPercent(year.pct_of_cdi).replace("+", "")} do CDI em 12 meses`;
                    })()}
                  </span>
                </span>
                <span className="font-semibold tabular-nums">
                  {formatMoney(holding.current_value, holding.currency, hidden)}
                </span>
                <button
                  type="button"
                  onClick={() => setSelected(holding)}
                  className={BTN_SECONDARY}
                >
                  Atualizar saldo
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Modal open={editingGoal} onClose={() => setEditingGoal(false)} title="Meta da reserva">
        <GoalForm
          overview={overview}
          onSaved={async () => {
            setEditingGoal(false);
            await onChanged();
          }}
        />
      </Modal>
      <Modal
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected?.name ?? "Reserva"}
      >
        {selected && (
          <HoldingDetail
            holdingId={selected.id}
            hidden={hidden}
            onChanged={onChanged}
            onDeleted={async () => {
              setSelected(null);
              await onChanged();
            }}
          />
        )}
      </Modal>
    </>
  );
}

function ReserveHero({
  overview,
  spending,
  hidden,
  suffix,
  onGoal,
}: {
  overview: ReserveOverview;
  spending: string | null;
  hidden: boolean;
  /** Como " em dólares", com as duas moedas na tela. */
  suffix: string;
  onGoal: () => void;
}) {
  const { currency, goal } = overview;
  const progress = goal ? progressPercent(overview.current_value, goal.target) : 0;
  const realMonths = reserveMonths(liquidReserve(overview), spending);
  return (
    <section
      aria-labelledby={`reserva-titulo-${currency}`}
      className="bg-panel text-on-panel rounded-[28px] px-6 pt-6 pb-7 sm:px-9 sm:pt-8 sm:pb-9"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={`reserva-titulo-${currency}`} className="text-on-panel-muted font-medium">
          Reserva de emergência{suffix}
        </h2>
      </div>
      <p className="font-display mt-4 text-[clamp(2.4rem,7vw,4rem)] leading-none font-semibold">
        {formatMoney(overview.current_value, currency, hidden)}
      </p>
      <p className="text-on-panel-muted mt-3 text-sm">
        Fora do patrimônio, das metas e do plano.
        {overview.cdi?.pct_of_cdi && (
          <>
            {" "}
            Nos últimos 12 meses, rendeu{" "}
            <strong className="text-on-panel">
              {hidden ? "••" : formatPercent(overview.cdi.pct_of_cdi).replace("+", "")} do CDI
            </strong>{" "}
            (média ponderada pelo valor).
          </>
        )}
      </p>
      {realMonths !== null && (
        <p className="text-on-panel-muted mt-2 text-sm">
          Pelo seu gasto médio real em Finanças, cobre{" "}
          <strong className="text-on-panel">{hidden ? "•••••" : monthsLabel(realMonths)}</strong>. O
          gasto &quot;Para terceiros&quot; fica de fora.
        </p>
      )}
      {goal ? (
        <div className="mt-6 flex max-w-xl flex-col gap-2">
          <div
            role="progressbar"
            aria-label="Quanto da meta já foi guardado"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={hidden ? undefined : progress}
            aria-valuetext={hidden ? "oculto" : undefined}
            className="bg-panel-line h-3 overflow-hidden rounded-full"
          >
            <span
              className="bg-accent block h-full rounded-full"
              style={{ width: `${hidden ? 0 : progress}%` }}
            />
          </div>
          <p className="text-sm">
            <span className="font-semibold">
              {hidden ? "••" : MONTHS.format(progress)}% da meta
            </span>{" "}
            de {formatMoney(goal.target, currency, hidden)}
            {overview.months_covered !== null && (
              <>
                {" "}
                · cobre {hidden ? "••" : MONTHS.format(Number(overview.months_covered))} de{" "}
                {goal.months} meses pelo custo que você definiu (
                {formatMoney(goal.monthly_cost, currency, hidden)} por mês)
              </>
            )}
          </p>
          {Number(overview.locked_value) > 0 && (
            <p className="text-on-panel-muted text-sm">
              {formatMoney(overview.locked_value, currency, hidden)} só vence depois de hoje: não dá
              para sacar já.
            </p>
          )}
          <button
            type="button"
            onClick={onGoal}
            className="text-on-panel self-start text-sm font-semibold underline underline-offset-4"
          >
            Ajustar meta
          </button>
        </div>
      ) : (
        <button type="button" onClick={onGoal} className={`${BTN_ACCENT} mt-6`}>
          Definir meta (meses de custo de vida)
        </button>
      )}
    </section>
  );
}

function Tile({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className={TILE}>
      <dt className="text-muted text-sm first-letter:uppercase">{label}</dt>
      <dd className="text-lg">{children}</dd>
    </div>
  );
}

const MONTH_OPTIONS = [3, 6, 9, 12, 24];

function GoalForm({
  overview,
  onSaved,
}: {
  overview: ReserveOverview;
  onSaved: () => Promise<void>;
}) {
  const goal = overview.goal;
  const [cost, setCost] = useState(goal ? goal.monthly_cost.replace(".", ",") : "");
  const [months, setMonths] = useState(String(goal?.months ?? 6));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const amount = parseDecimalInput(cost, 2);
    if (amount === null || /^0(\.0*)?$/.test(amount)) {
      setError(`Informe o custo de vida por mês (${DECIMAL_HINT}).`);
      return;
    }
    const count = Number(months);
    if (!Number.isInteger(count) || count < 1 || count > 120) {
      setError("Meses: de 1 a 120.");
      return;
    }
    void run(() => api.setReserveGoal(overview.currency, amount, count));
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        O mais comum é guardar de 6 a 12 meses do que você gasta por mês. Quem tem renda variável
        costuma guardar mais.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Custo de vida por mês
          <MoneyInput
            value={cost}
            onChange={(event) => setCost(event.target.value)}
            placeholder="4.000,00"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Meses de reserva
          <input
            type="number"
            min={1}
            max={120}
            value={months}
            onChange={(event) => setMonths(event.target.value)}
            className={FIELD}
            list="meses-sugeridos"
          />
          <datalist id="meses-sugeridos">
            {MONTH_OPTIONS.map((option) => (
              <option key={option} value={option} />
            ))}
          </datalist>
        </label>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Salvar meta"}
        </button>
        {goal && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.deleteReserveGoal(overview.currency))}
            className="text-loss text-sm font-semibold underline-offset-4 hover:underline"
          >
            Remover meta
          </button>
        )}
      </div>
    </form>
  );
}

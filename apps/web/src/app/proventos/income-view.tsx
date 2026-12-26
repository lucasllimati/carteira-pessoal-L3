"use client";

import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { TableDownload } from "@/components/table-download";
import { INCOME_COLUMNS } from "@/lib/screen-tables";
import { incomeInReais, portfolioInReais } from "@/lib/in-reais";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type ReactNode, useEffect, useMemo, useState, useRef } from "react";

import { TermHint } from "@/components/term-hint";
import { EditedBadge } from "@/components/edited-badge";
import { IncomeForm, KIND_LABEL, type Values } from "@/components/income-form";
import { RevealGate } from "@/components/reveal-gate";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { SheetDownload } from "@/components/sheet-download";
import { ShowMore } from "@/components/show-more";
import { PRIMARY, toField } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import { IncomeSearchPanel } from "./income-search";
import { IncomeAnalysisCard } from "./income-analysis";
import { BillsCard } from "./bills-card";
import { FindIncome } from "./find-income-card";
import { RealGrowthCard } from "./real-growth-card";
import { AnnouncedList } from "./announced-list";
import { OutlookCard } from "./outlook-card";
import * as api from "@/lib/api";
import { paidOnExDate } from "@/lib/income-check";
import type { IncomeEventItem, IncomeOverview } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import type { GlossaryTerm } from "@/lib/glossary";
import {
  formatDate,
  formatMoney,
  formatPercent,
  formatPerUnit,
  formatQuantity,
  toChartNumber,
} from "@/lib/format";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import { count } from "@/lib/plural";
import { Story } from "@/components/story";
import { averageNote, estimatedNote, incomeStory } from "@/lib/income-story";
import {
  heldIncome,
  incomeCurrencies,
  portfolioYield,
  portfolioYieldOnCost,
  upcomingByYear,
  yearOverYear,
  type YearChange,
} from "@/lib/income-yield";
import { todayIso } from "@/lib/forms";
import { partsText } from "@/lib/income-groups";
import { BTN_ACCENT, BTN_PANEL, CARD, ROW_LINK, ROW_QUIET } from "@/components/ui";

const MONTH_NAMES = [
  "Jan",
  "Fev",
  "Mar",
  "Abr",
  "Mai",
  "Jun",
  "Jul",
  "Ago",
  "Set",
  "Out",
  "Nov",
  "Dez",
];

export function IncomeView() {
  const { hidden, refresh, activePortfolioId } = usePortfolio();
  const income = useResource(api.getIncome);
  const [creating, setCreating] = useState(false);
  const [preset, setPreset] = useState<Partial<Values> | undefined>();
  const [editing, setEditing] = useState<IncomeEventItem | null>(null);
  // Sobe a cada pedido de abrir a busca (link de fora ou "Buscar proventos em dólar").
  const [checking, setChecking] = useState(0);

  // Atalho do "+" do celular (?novo=1): abre o formulário, inclusive quando a página
  // já estava aberta (a URL muda sem remontar o componente).
  const params = useSearchParams();
  const router = useRouter();
  useEffect(() => {
    if (params.get("novo") === "1") {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reage à URL
      setCreating(true);
      router.replace("/proventos", { scroll: false });
    }
    // Vindo de uma compra ou venda corrigida: abre a busca, sem rodar nada sozinha
    // (a consulta à B3 e ao Yahoo continua no clique da pessoa).
    if (params.get("conferir") === "1") {
      setChecking((n) => n + 1);
      router.replace("/proventos", { scroll: false });
    }
  }, [params, router]);

  function close() {
    setCreating(false);
    setEditing(null);
    setPreset(undefined);
  }

  async function saved() {
    close();
    await recalculated();
  }

  // Os proventos entram no resultado e no DY das outras telas: recarrega a carteira junto.
  async function recalculated() {
    await Promise.all([income.reload(), refresh()]);
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Proventos</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted max-w-prose">
          Dividendos, JCP (juros sobre capital próprio, um tipo de dividendo que já chega com o
          imposto descontado) e rendimentos de FIIs que caíram na conta. Importe o Excel de
          Movimentação da B3 em{" "}
          <Link
            href="/importar"
            className="text-brand font-medium underline-offset-4 hover:underline"
          >
            Importar
          </Link>{" "}
          ou registre à mão.
        </p>
        <button type="button" onClick={() => setCreating(true)} className={PRIMARY}>
          Registrar provento
        </button>
      </div>

      {income.state.kind === "loading" && (
        <div role="status" className="grid gap-3 sm:grid-cols-4">
          <span className="sr-only">Carregando os proventos…</span>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="bg-surface h-24 animate-pulse rounded-2xl" />
          ))}
        </div>
      )}
      {income.state.kind === "error" && (
        <LoadError message={income.state.message} onRetry={income.reload} />
      )}
      {income.state.kind === "ready" &&
        (income.state.data.events.length === 0 ? (
          <>
            {income.state.data.announced.length > 0 && (
              <section
                aria-label="Proventos a caminho"
                className="bg-surface rounded-2xl p-5 sm:p-6"
              >
                <AnnouncedList items={income.state.data.announced} hidden={hidden} />
              </section>
            )}
            <EmptyIncome onCreate={() => setCreating(true)} />
          </>
        ) : (
          <IncomeDashboard
            data={income.state.data}
            hidden={hidden}
            onChanged={recalculated}
            onEdit={setEditing}
            onSearch={() => setChecking((n) => n + 1)}
          />
        ))}

      {income.state.kind === "ready" && income.state.data.events.length > 0 && (
        <FindIncome
          events={income.state.data.events}
          hidden={hidden}
          onSearch={() => setChecking((n) => n + 1)}
          onRecord={(event, deposit) => {
            setPreset({
              mode: "total",
              ticker: event.ticker,
              kind: event.kind,
              // O dia do anúncio, e não o do depósito: é ele que tira o estimado do lugar.
              pay_date: event.pay_date,
              amount: toField(deposit.amount),
              currency: event.currency,
              reimbursement: true,
            });
            setCreating(true);
          }}
        />
      )}
      {income.state.kind === "ready" && (
        <IncomeTools
          key={checking}
          startOpen={checking > 0 || income.state.data.events.length === 0}
          focus={checking > 0}
        >
          <IncomeSearchPanel key={activePortfolioId ?? "principal"} onDone={recalculated} />
        </IncomeTools>
      )}
      {income.state.kind === "ready" && income.state.data.events.length > 0 && (
        <details className="bg-surface rounded-2xl p-5 sm:p-6">
          <summary className="font-display cursor-pointer text-lg font-semibold">
            Editar proventos na planilha
          </summary>
          <p className="text-muted mt-3 mb-4 max-w-prose text-sm">
            Baixa a carteira em Excel, com os proventos na segunda aba. Depois de editar, envie o
            arquivo em{" "}
            <Link href="/importar" className="text-ink font-medium underline underline-offset-4">
              Importar investimentos
            </Link>
            : você confere o antes e o depois antes de gravar.
          </p>
          <SheetDownload excelOnly />
        </details>
      )}

      <Modal
        open={creating || editing !== null}
        onClose={close}
        title={editing ? `Editar provento de ${editing.ticker}` : "Registrar provento"}
      >
        <RevealGate key={editing?.id ?? "novo"} hidden={hidden && editing !== null}>
          <IncomeForm event={editing} preset={preset} onSaved={saved} />
        </RevealGate>
      </Modal>
    </div>
  );
}

/**
 * Sem nenhum provento, as ferramentas abrem: buscar os estimados é o primeiro passo. Só a
 * chegada decide: depois de gravar, o bloco fica aberto para mostrar o resultado.
 */
function IncomeTools({
  startOpen,
  focus,
  children,
}: {
  startOpen: boolean;
  /** Rola até aqui ao montar (link de Compras e vendas). */
  focus: boolean;
  children: ReactNode;
}) {
  const [open] = useState(startOpen);
  const box = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (focus) box.current?.scrollIntoView({ block: "start" });
  }, [focus]);
  return (
    <details ref={box} open={open} className="bg-surface group rounded-2xl p-5 sm:p-6">
      <summary className="font-display cursor-pointer text-lg font-semibold">
        Buscar proventos
      </summary>
      <div className="mt-4 flex flex-col gap-6">{children}</div>
    </details>
  );
}

function EmptyIncome({ onCreate }: { onCreate: () => void }) {
  return (
    <section className="bg-panel text-on-panel rounded-[28px] px-6 py-10 sm:px-10">
      <h2 className="font-display max-w-xl text-3xl font-semibold text-balance">
        Acompanhe a renda que a carteira paga
      </h2>
      <ol className="text-on-panel-muted mt-4 flex max-w-prose list-decimal flex-col gap-1.5 pl-5">
        <li>Na Área do Investidor da B3, abra Extratos e depois Movimentação.</li>
        <li>Baixe em Excel e envie em Importar: dividendos, JCP e rendimentos entram sozinhos.</li>
        <li>Para os ativos em dólar, use Buscar proventos, logo abaixo, ou registre à mão.</li>
      </ol>
      <div className="mt-6 flex flex-wrap gap-3">
        <Link href="/importar" className={BTN_ACCENT}>
          Importar extrato da B3
        </Link>
        <button type="button" onClick={onCreate} className={BTN_PANEL}>
          Registrar à mão
        </button>
      </div>
    </section>
  );
}

/** Moeda com ativos, mas sem nenhum provento gravado: diz por que está vazia e o que fazer. */
export function NoIncomeYet({
  currency,
  tickers,
  onSearch,
}: {
  currency: CurrencyCode;
  tickers: string[];
  onSearch: () => void;
}) {
  const money = currency === "USD" ? "dólar" : "real";
  return (
    <section aria-labelledby="sem-proventos" className={`${CARD} items-start`}>
      <h2 id="sem-proventos" className="font-display text-lg font-semibold">
        Nenhum provento em {money} ainda
      </h2>
      <p className="text-muted max-w-prose text-sm">
        Você tem {count(tickers.length, "ativo")} em {money}
        {tickers.length > 0 &&
          ` (${tickers.slice(0, 6).join(", ")}${tickers.length > 6 ? "…" : ""})`}
        .{" "}
        {currency === "USD"
          ? "O extrato da B3 não traz os proventos do exterior. A busca calcula, pelo histórico público, o que a sua posição recebeu, já sem os 30% que os EUA retêm, e você confere antes de lançar."
          : "Importe o extrato da B3 ou use a busca, que calcula o que a sua posição recebeu."}
      </p>
      <button type="button" onClick={onSearch} className={PRIMARY}>
        Buscar proventos
      </button>
    </section>
  );
}

function IncomeDashboard({
  data,
  hidden,
  onChanged,
  onEdit,
  onSearch,
}: {
  data: IncomeOverview;
  hidden: boolean;
  onChanged: () => Promise<void>;
  onEdit: (event: IncomeEventItem) => void;
  onSearch: () => void;
}) {
  const { data: portfolio, quotes, activePortfolio } = usePortfolio();
  const currencies = useMemo(
    () => incomeCurrencies(data.summary, portfolio?.positions ?? []),
    [data.summary, portfolio?.positions],
  );
  const view = useMoneyView(currencies);
  const [limit, setLimit] = useState(15);
  const { all, currency, rate } = view;
  // Em "Tudo", os totais somam em reais e o extrato mostra cada provento na moeda dele.
  const shown = useMemo(() => (rate ? incomeInReais(data, rate) : data), [data, rate]);
  const summary = shown.summary.find((s) => s.currency === currency);
  const months = shown.months.filter((m) => m.currency === currency);
  const tickers = shown.tickers.filter((t) => t.currency === currency);
  const events = data.events.filter((e) => all || e.currency === currency);
  const heldPositions = (portfolio?.positions ?? []).filter((p) => all || p.currency === currency);
  const money = (value: string) => formatMoney(value, currency, hidden);
  const stock =
    portfolio && rate
      ? portfolioInReais(portfolio, rate).summary[0]
      : portfolio?.summary.find((s) => s.currency === currency);
  // DY e YoC só com os ativos que a carteira tem hoje (os vendidos ficam de fora).
  const held = heldIncome(
    tickers,
    heldPositions.map((p) => p.ticker),
  );
  const dy = summary ? portfolioYield(held, stock) : null;
  const yoc = summary && stock ? portfolioYieldOnCost(held, stock.total_cost) : null;
  const yocNote =
    yoc !== null ? `YoC: ${formatPercent(yoc, hidden).replace("+", "")} do custo` : null;
  const story = summary ? incomeStory(summary, hidden) : null;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        {story ? <Story text={story} /> : <span />}
        <MoneyFilter view={view} />
      </div>
      {!summary && (
        <NoIncomeYet
          currency={currency}
          tickers={heldPositions.map((p) => p.ticker)}
          onSearch={onSearch}
        />
      )}
      {summary && (
        <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
          <Kpi
            label="12 meses fechados"
            value={money(summary.last_12_months)}
            note={
              [
                dy !== null
                  ? `DY: ${formatPercent(dy, hidden).replace("+", "")} do valor de hoje`
                  : quotes
                    ? null
                    : "Ligue as cotações para ver o DY",
                yocNote,
                estimatedNote(summary.estimated_12_months, money),
              ]
                .filter(Boolean)
                .join(" · ") || undefined
            }
            hint={
              dy !== null ? "Dividend yield (DY)" : yoc !== null ? "Yield on cost (YoC)" : undefined
            }
            highlight
          />
          <Kpi
            label="Média por mês"
            value={money(summary.monthly_average)}
            note={averageNote(summary.average_months)}
          />
          <Kpi
            label="Este mês"
            value={money(summary.this_month)}
            note={[
              estimatedNote(summary.estimated_this_month, money),
              `Mês passado: ${money(summary.previous_month)}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          />
          <Kpi
            label="Total recebido"
            value={money(summary.total)}
            note={[
              estimatedNote(summary.estimated_total, money),
              summary.upcoming === "0.00"
                ? "Só o que já caiu"
                : `A receber: ${money(summary.upcoming)}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          />
        </dl>
      )}
      {summary && summary.estimated_total !== "0.00" && (
        <p className="text-muted text-sm">
          {currency === "BRL" || all
            ? "Estimado é o que a B3 anunciou com a data já passada e nenhum extrato confirmou. O Excel de Movimentação da B3 traz o valor exato e substitui a estimativa. "
            : "Estimado é o que o histórico do Yahoo diz que a sua posição recebeu, já sem os 30% que os EUA retêm. Registre à mão o valor recebido para substituir a estimativa."}
          {currency === "BRL" && (
            <Link href="/importar" className="text-brand font-medium hover:underline">
              Importar o extrato
            </Link>
          )}
        </p>
      )}

      {summary && (
        <>
          <OutlookCard
            outlook={shown.outlook}
            events={shown.events}
            announced={data.announced}
            currency={currency}
            today={todayIso()}
            hidden={hidden}
          />

          <IncomeAnalysisCard
            currency={currency}
            rate={rate}
            hidden={hidden}
            revision={data}
            firstIncome={data.events.reduce<string | null>(
              (first, e) => (first === null || e.pay_date < first ? e.pay_date : first),
              null,
            )}
          />

          {currency === "BRL" && <RealGrowthCard hidden={hidden} />}
          {activePortfolio?.is_main && currency === "BRL" && (
            <BillsCard
              lastTwelve={data.summary.find((s) => s.currency === "BRL")?.last_12_months ?? "0.00"}
              yearlyPct={all ? null : (dy ?? yoc)}
              hidden={hidden}
            />
          )}

          <section aria-labelledby="por-ativo" className="bg-surface rounded-2xl p-5 sm:p-6">
            <h2 id="por-ativo" className="font-display mb-1 text-lg font-semibold">
              Quem mais pagou
            </h2>
            <p className="text-muted mb-4 text-sm">
              Nos 12 meses fechados (sem o mês em curso). Yield on cost é o rendimento sobre o que
              você pagou: proventos ÷ custo do ativo.
            </p>
            <TickerRanking tickers={tickers} money={money} hidden={hidden} />
          </section>
          <section aria-labelledby="historico" className="bg-surface rounded-2xl p-5 sm:p-6">
            <h2 id="historico" className="font-display mb-1 text-lg font-semibold">
              Histórico por ano
            </h2>
            <p className="text-muted mb-4 text-sm">
              Quanto mais escuro o mês, mais ele pagou dentro do histórico todo. O ano de hoje é
              comparado pelos meses já fechados, com os mesmos meses do ano anterior.
            </p>
            <YearTable
              months={months}
              upcoming={upcomingByYear(
                shown.events.filter((e) => e.currency === currency),
                todayIso(),
              )}
              money={money}
              hidden={hidden}
              today={todayIso()}
            />
          </section>

          <section aria-labelledby="extrato-proventos" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="extrato-proventos" className="font-display text-xl font-semibold">
                Extrato de proventos
              </h2>
              <TableDownload
                hidden={hidden}
                screen="proventos"
                what="os proventos"
                columns={INCOME_COLUMNS}
                rows={events}
              />
            </div>
            <p className="text-muted -mt-2 text-sm">
              Quando há valor por cota, o total muda sozinho se você corrigir as compras.
            </p>
            <ul className="bg-surface divide-line divide-y overflow-hidden rounded-2xl">
              {events.slice(0, limit).map((event) => (
                <EventRow
                  key={event.id}
                  event={event}
                  hidden={hidden}
                  onChanged={onChanged}
                  onEdit={onEdit}
                />
              ))}
            </ul>
            {events.length > limit && (
              <ShowMore remaining={events.length - limit} onClick={() => setLimit((n) => n + 30)} />
            )}
          </section>
        </>
      )}
    </>
  );
}

function Kpi({
  label,
  value,
  note,
  hint,
  highlight = false,
}: {
  label: string;
  value: string;
  note?: string;
  hint?: GlossaryTerm;
  highlight?: boolean;
}) {
  return (
    <div
      className={`flex flex-col gap-1 rounded-2xl p-4 sm:p-5 ${highlight ? "bg-panel text-on-panel" : "bg-surface"}`}
    >
      <dt className={`text-sm ${highlight ? "text-on-panel-muted" : "text-muted"}`}>{label}</dt>
      <dd className="font-display text-2xl font-semibold tabular-nums">{value}</dd>
      {note && (
        <dd className={`text-xs ${highlight ? "text-on-panel-muted" : "text-muted"}`}>
          {note}
          {hint && <TermHint term={hint} className="ml-1" />}
        </dd>
      )}
    </div>
  );
}

function TickerRanking({
  tickers,
  money,
  hidden,
}: {
  tickers: IncomeOverview["tickers"];
  money: (value: string) => string;
  hidden: boolean;
}) {
  const active = tickers.filter((t) => toChartNumber(t.last_12_months) > 0).slice(0, 10);
  if (active.length === 0)
    return <p className="text-muted text-sm">Nenhum provento nos 12 meses fechados.</p>;
  const max = Math.max(...active.map((t) => toChartNumber(t.last_12_months)));
  return (
    <ol className="flex flex-col gap-3.5">
      {active.map((t) => (
        <li
          key={t.ticker}
          className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5"
        >
          <span className="font-semibold">{t.ticker}</span>
          <span className="text-right text-sm tabular-nums">{money(t.last_12_months)}</span>
          <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
            <span
              className="bg-chart block h-full rounded-full"
              style={{
                width: hidden
                  ? "0%"
                  : `${Math.max((toChartNumber(t.last_12_months) / max) * 100, 2)}%`,
              }}
            />
          </span>
          <span className="text-muted text-right text-xs tabular-nums">
            {t.yield_on_cost === null
              ? "sem posição"
              : `${formatPercent(t.yield_on_cost, hidden).replace("+", "")} a.a.`}
          </span>
          {partsText(t.ticker, t.parts, money) && (
            <span className="text-muted col-span-2 text-xs">
              {partsText(t.ticker, t.parts, money)}, desde o início
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}

function YearTable({
  months,
  upcoming,
  money,
  hidden,
  today,
}: {
  months: IncomeOverview["months"];
  /** Por ano, o que ainda vai cair: fica fora do total recebido. */
  upcoming: Map<string, string>;
  money: (value: string) => string;
  hidden: boolean;
  today: string;
}) {
  const changes = yearOverYear(months, today);
  const years = [...new Set(months.map((m) => m.month.slice(0, 4)))].sort().reverse();
  const value = (year: string, month: number) =>
    months.find((m) => m.month === `${year}-${String(month).padStart(2, "0")}`)?.amount ?? null;
  // Mapa de calor de um tom só (skill dataviz: sequencial = um matiz, claro → escuro). O
  // número continua escrito, então a cor nunca é a única pista; oculto, some o tom.
  const peak = Math.max(0, ...months.map((m) => toChartNumber(m.amount)));
  const bare = (amount: string) => money(amount).replace(/^R\$\s?|^US\$\s?/, "");
  const tint = (amount: string | null) => {
    const share = amount === null || peak === 0 || hidden ? 0 : toChartNumber(amount) / peak;
    return share > 0
      ? {
          background: `color-mix(in oklab, var(--series-1) ${Math.round(8 + share * 30)}%, transparent)`,
        }
      : undefined;
  };
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label="Histórico de proventos por ano (role para os lados)"
      className="focus-visible:outline-brand -mx-1 overflow-x-auto rounded-lg px-1 focus-visible:outline-2"
    >
      <table className="w-full min-w-[44rem] text-sm">
        <thead className="text-muted text-xs">
          <tr>
            <th scope="col" className="py-2 pr-2 text-left font-medium">
              Ano
            </th>
            {MONTH_NAMES.map((name) => (
              <th key={name} scope="col" className="px-1 py-2 text-right font-medium">
                {name}
              </th>
            ))}
            <th scope="col" className="py-2 pl-2 text-right font-medium">
              Recebido
            </th>
            <th scope="col" className="py-2 pl-3 text-right font-medium">
              Contra o ano anterior
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {years.map((year) => (
            <tr key={year}>
              <th scope="row" className="py-2.5 pr-2 text-left font-semibold">
                {year}
              </th>
              {MONTH_NAMES.map((name, index) => {
                const amount = value(year, index + 1);
                return (
                  <td
                    key={name}
                    style={tint(amount)}
                    className="text-ink px-1 py-2.5 text-right text-xs tabular-nums first-of-type:rounded-l"
                  >
                    {amount === null || toChartNumber(amount) === 0 ? "–" : bare(amount)}
                  </td>
                );
              })}
              <td className="py-2.5 pl-2 text-right text-sm font-semibold tabular-nums">
                {bare(
                  subtractMoney(
                    sumMoney(
                      months.filter((m) => m.month.startsWith(`${year}-`)).map((m) => m.amount),
                    ),
                    upcoming.get(year) ?? "0.00",
                  ),
                )}
                {upcoming.has(year) && (
                  <span className="text-muted block font-normal whitespace-nowrap">
                    + {bare(upcoming.get(year) ?? "0.00")} a receber
                  </span>
                )}
              </td>
              <td className="py-2.5 pl-3 text-right text-xs whitespace-nowrap tabular-nums">
                <YearChangeText change={changes.get(year)} hidden={hidden} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function YearChangeText({ change, hidden }: { change: YearChange | undefined; hidden: boolean }) {
  if (!change || change.change === null) return <span className="text-muted">–</span>;
  const down = change.change.startsWith("-");
  return (
    <span className="flex flex-col items-end">
      <span className={hidden ? "" : down ? "text-loss" : "text-gain"}>
        {hidden ? "" : <span aria-hidden="true">{down ? "▼ " : "▲ "}</span>}
        {formatPercent(change.change, hidden)}
      </span>
      {change.through !== null && (
        <span className="text-muted">até {MONTH_NAMES[change.through - 1]}</span>
      )}
    </span>
  );
}

function EventRow({
  event,
  hidden,
  onChanged,
  onEdit,
}: {
  event: IncomeEventItem;
  hidden: boolean;
  onChanged: () => Promise<void>;
  onEdit: (event: IncomeEventItem) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setError(null);
    setBusy(true);
    try {
      await api.deleteIncome(event.id);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível excluir.");
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3.5">
      <div className="min-w-0 basis-full sm:flex-1 sm:basis-0">
        <p className="font-semibold">
          {event.ticker}
          <span className="text-muted ml-2 text-sm font-normal">{KIND_LABEL[event.kind]}</span>
        </p>
        <p className="text-muted text-sm tabular-nums">
          {event.pay_date > todayIso() ? "Previsto para" : "Pago em"} {formatDate(event.pay_date)}
          {event.source === "import"
            ? `, do arquivo ${event.import_file_name ?? "importado"}`
            : event.source === "auto"
              ? event.per_share
                ? `, estimado pelo histórico do Yahoo${paidOnExDate(event) ? " (data-ex: falta o dia do pagamento)" : ""}`
                : ", estimado do anúncio da B3"
              : ", registrado à mão"}
        </p>
        {event.edited_at && <EditedBadge />}
        {event.reimbursement && (
          <p className="text-xs">
            <span className="bg-mist rounded-full px-2 py-0.5 font-medium">
              reembolso de aluguel
            </span>
          </p>
        )}
        {event.per_share && event.quantity && (
          <p className="text-muted text-xs">
            {formatPerUnit(event.per_share, event.currency, hidden)} por cota ×{" "}
            {formatQuantity(event.quantity, hidden)} na data com
          </p>
        )}
        {event.source === "auto" && (
          <p className="text-muted text-xs">
            <span className="bg-mist text-ink mr-1.5 rounded-full px-2 py-0.5 font-medium">
              estimado
            </span>
            {event.quantity && !event.per_share
              ? `${formatQuantity(event.quantity, hidden)} ${event.kind === "rendimento" ? "cotas" : "ações"} na data com`
              : ""}
            {event.gross_amount && event.gross_amount !== event.amount
              ? ` · bruto ${formatMoney(event.gross_amount, event.currency, hidden)}, ${event.currency === "USD" ? "sem os 30% que os EUA retêm" : "IR retido na fonte descontado"}`
              : ""}
            {event.per_share && !event.gross_amount ? "Sem descontar imposto retido" : ""}.{" "}
            {event.currency === "BRL"
              ? "O Excel de Movimentação da B3 traz o valor exato e substitui este."
              : "Registre à mão o valor recebido para substituir este."}
          </p>
        )}
      </div>
      <span className="text-gain font-semibold tabular-nums">
        +{formatMoney(event.amount, event.currency, hidden)}
      </span>
      {confirming ? (
        <span className="ml-auto flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">
            {event.source === "auto"
              ? "Excluir? A busca e a conferência não trazem de volta."
              : event.source === "import"
                ? "Excluir? Para recuperar depois, importe o arquivo de novo e toque em Trazer de volta."
                : "Excluir?"}
          </span>
          <button
            type="button"
            autoFocus
            disabled={busy}
            onClick={() => void remove()}
            aria-label={`Sim, excluir provento de ${event.ticker} pago em ${formatDate(event.pay_date)}`}
            className="text-loss font-semibold hover:underline disabled:opacity-60"
          >
            Sim
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => setConfirming(false)}
            aria-label={`Não excluir provento de ${event.ticker} pago em ${formatDate(event.pay_date)}`}
            className="text-muted hover:underline"
          >
            Não
          </button>
        </span>
      ) : (
        <span className="ml-auto flex items-center gap-1 text-sm">
          {event.source !== "auto" && (
            <button
              type="button"
              onClick={() => onEdit(event)}
              aria-label={`Editar provento de ${event.ticker} pago em ${formatDate(event.pay_date)}`}
              className={ROW_LINK}
            >
              Editar
            </button>
          )}
          <button
            type="button"
            onClick={() => setConfirming(true)}
            aria-label={`Excluir provento de ${event.ticker} pago em ${formatDate(event.pay_date)}`}
            className={ROW_QUIET}
          >
            Excluir
          </button>
        </span>
      )}
      {error && (
        <p role="alert" className="text-loss basis-full text-sm">
          {error}
        </p>
      )}
    </li>
  );
}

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
import { PhoneFold } from "@/components/phone-fold";
import { ShowMore } from "@/components/show-more";
import { PRIMARY, toField } from "@/components/trade-form";
import { DailyIncome } from "@/components/daily-income";
import { useResource } from "@/components/use-resource";
import { IncomeSearchPanel } from "./income-search";
import { IncomeAnalysisCard } from "./income-analysis";
import { BillsCard } from "./bills-card";
import { FindIncome } from "./find-income-card";
import { RealGrowthCard } from "./real-growth-card";
import { AnnouncedList } from "./announced-list";
import { HistoryCard } from "./history-card";
import { DependenceCard } from "./dependence-card";
import { BrokerCheckCard } from "./broker-check-card";
import { MonthPanel } from "./month-card";
import { OutlookCard } from "./outlook-card";
import { IncomeCalendar } from "./income-calendar";
import { IncomePicker } from "./income-picker";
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
import { count } from "@/lib/plural";
import { Story } from "@/components/story";
import { incomeMonth } from "@/lib/income-month";
import { averageNote, estimatedNote, incomeStory } from "@/lib/income-story";
import {
  heldIncome,
  incomeCurrencies,
  portfolioYield,
  portfolioYieldOnCost,
} from "@/lib/income-yield";
import { todayIso } from "@/lib/forms";
import { partsText } from "@/lib/income-groups";
import { CLASS_LABEL } from "@/lib/classes";
import {
  incomeNames,
  NO_PICKS,
  outlookOf,
  pickCount,
  picked,
  receivedSums,
} from "@/lib/income-picks";
import { orderRows } from "@/lib/table-sort";
import { BTN_ACCENT, BTN_PANEL, CARD, FIELD_BASE, ROW_LINK, ROW_QUIET } from "@/components/ui";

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
      <DailyIncome onChanged={recalculated} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted">
          Dividendos, JCP (juros sobre capital próprio, um tipo de dividendo que já chega com o
          imposto descontado) e rendimentos de FIIs que caíram na conta. Importe o Excel de
          Movimentação da B3 em{" "}
          <Link
            href="/importar"
            className="text-brand font-medium underline-offset-4 hover:underline"
          >
            Importar
          </Link>{" "}
          ou registre à mão. Caiu mesmo?{" "}
          <Link
            href="/financas/investimentos"
            className="text-brand font-medium underline-offset-4 hover:underline"
          >
            Conferir com o banco
          </Link>
          .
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
            onAnnounced={(ticker, currency, kind) => {
              setPreset({ mode: "per_share", ticker, currency, ...(kind && { kind }) });
              setCreating(true);
            }}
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
          <IncomeSearchPanel
            key={activePortfolioId ?? "principal"}
            firstTime={income.state.data.events.length === 0}
            onDone={recalculated}
          />
        </IncomeTools>
      )}
      {income.state.kind === "ready" && income.state.data.events.length > 0 && (
        <details className="bg-surface rounded-2xl p-5 sm:p-6">
          <summary className="font-display cursor-pointer text-lg font-semibold">
            Editar proventos na planilha
          </summary>
          <p className="text-muted mt-3 mb-4 text-sm">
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
      <h2 className="font-display text-3xl font-semibold text-pretty">
        Acompanhe a renda que a carteira paga
      </h2>
      <ol className="text-on-panel-muted mt-4 flex list-decimal flex-col gap-1.5 pl-5">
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
      <p className="text-muted text-sm">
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
  onAnnounced,
}: {
  data: IncomeOverview;
  hidden: boolean;
  onChanged: () => Promise<void>;
  onEdit: (event: IncomeEventItem) => void;
  onSearch: () => void;
  /** `kind`: o do último pagamento do ativo. */
  onAnnounced: (ticker: string, currency: CurrencyCode, kind?: api.IncomeKind) => void;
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
  const [asked, setPicks] = useState(NO_PICKS);
  const [order, setOrder] = useState<EventOrder>("new");
  const today = todayIso();
  const names = useMemo(
    () => incomeNames(shown.tickers, portfolio?.positions ?? []),
    [shown.tickers, portfolio?.positions],
  );
  const { options, picks } = useMemo(() => {
    const items = shown.events
      .filter((e) => e.currency === currency)
      .map((e) => ({ kind: e.kind, ticker: names.mainOf(e.ticker) }));
    const unique = <T extends string>(values: T[]) => [...new Set(values)].sort();
    const custom = new Map((portfolio?.custom_classes ?? []).map((c) => [c.id, c.name]));
    const className = (key: string) =>
      custom.get(key) ?? CLASS_LABEL[key as api.AssetClass] ?? "Classe apagada";
    const kinds = unique(items.map((e) => e.kind));
    const codes = unique(items.map((e) => e.ticker));
    const classes = unique(codes.map(names.classOf));
    return {
      options: {
        kinds: kinds.map((kind) => [kind, KIND_LABEL[kind]] as const),
        classes: classes.map((key) => [key, className(key)] as const),
        tickers: codes.map((code) => [code, code] as const),
      },
      // Trocar a moeda pode deixar um filtro sem opção: ele deixa de valer.
      picks: {
        kinds: asked.kinds.filter((kind) => kinds.includes(kind)),
        classes: asked.classes.filter((key) => classes.includes(key)),
        tickers: asked.tickers.filter((code) => codes.includes(code)),
      },
    };
  }, [shown.events, currency, names, portfolio?.custom_classes, asked]);
  const filtered = pickCount(picks) > 0;
  const keep = (code: string, kind?: api.IncomeKind) => {
    const ticker = names.mainOf(code);
    return picked(picks, { ticker, classKey: names.classOf(ticker), kind });
  };
  const mine = shown.events.filter((e) => e.currency === currency && keep(e.ticker, e.kind));
  const received = receivedSums(mine, today);
  const tickers = shown.tickers.filter((t) => t.currency === currency && keep(t.ticker));
  const events = orderEvents(
    data.events.filter((e) => (all || e.currency === currency) && keep(e.ticker, e.kind)),
    order,
  );
  const upcoming = (months: IncomeOverview["outlook"]) =>
    filtered ? outlookOf(months, (ticker) => keep(ticker)) : months;
  const month = incomeMonth(
    mine,
    upcoming(shown.this_month).find((m) => m.currency === currency),
    today,
    names.mainOf,
  );
  const heldPositions = (portfolio?.positions ?? []).filter((p) => all || p.currency === currency);
  const money = (value: string) => formatMoney(value, currency, hidden);
  const stock =
    portfolio && rate
      ? portfolioInReais(portfolio, rate).summary[0]
      : portfolio?.summary.find((s) => s.currency === currency);
  // Com um filtro, o rendimento sobre a carteira inteira não diria nada.
  // DY e YoC só com os ativos que a carteira tem hoje (os vendidos ficam de fora).
  const held = heldIncome(
    tickers,
    heldPositions.map((p) => p.ticker),
  );
  const dy = summary && !filtered ? portfolioYield(held, stock) : null;
  const yoc = summary && stock && !filtered ? portfolioYieldOnCost(held, stock.total_cost) : null;
  const yocNote =
    yoc !== null ? `YoC: ${formatPercent(yoc, hidden).replace("+", "")} do custo` : null;
  // Nos primeiros dias, "R$ 0,00" não diz nada: vale o último mês fechado.
  const monthStarting =
    !filtered &&
    summary !== undefined &&
    received.thisMonth === "0.00" &&
    summary.previous_month !== "0.00";
  const story = summary && !filtered ? incomeStory(summary, hidden) : null;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        {story ? <Story text={story} /> : <span />}
        <MoneyFilter view={view} />
      </div>
      {summary && <IncomePicker picks={picks} options={options} onChange={setPicks} />}
      {!summary && (
        <NoIncomeYet
          currency={currency}
          tickers={heldPositions.map((p) => p.ticker)}
          onSearch={onSearch}
        />
      )}
      {summary && (
        <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
          {monthStarting ? (
            <Kpi
              label="Mês passado"
              value={money(summary.previous_month)}
              note={[
                "Este mês ainda não caiu nada",
                month.total !== month.received && `Esperado até o fim: ${money(month.total)}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            />
          ) : (
            <Kpi
              label="Este mês"
              value={money(received.thisMonth)}
              note={
                filtered
                  ? "Só o que passa no filtro"
                  : [
                      estimatedNote(summary.estimated_this_month, money),
                      month.total !== month.received && `Esperado até o fim: ${money(month.total)}`,
                      `Mês passado: ${money(summary.previous_month)}`,
                    ]
                      .filter(Boolean)
                      .join(" · ")
              }
            />
          )}
          {received.thisYear === "0.00" && received.lastYear !== "0.00" ? (
            <Kpi
              label="Ano passado"
              value={money(received.lastYear)}
              note={`${today.slice(0, 4)} ainda não tem provento recebido`}
            />
          ) : (
            <Kpi
              label="Este ano"
              value={money(received.thisYear)}
              note={`Ano passado inteiro: ${money(received.lastYear)}`}
            />
          )}
          <Kpi
            label="12 meses fechados"
            value={money(filtered ? received.closedYear : summary.last_12_months)}
            note={
              filtered
                ? undefined
                : [
                    `${money(summary.monthly_average)} por mês (${averageNote(summary.average_months)})`,
                    dy !== null
                      ? `DY: ${formatPercent(dy, hidden).replace("+", "")} do valor de hoje`
                      : quotes
                        ? null
                        : "Ligue as cotações para ver o DY",
                    yocNote,
                  ]
                    .filter(Boolean)
                    .join(" · ")
            }
            hint={
              dy !== null ? "Dividend yield (DY)" : yoc !== null ? "Yield on cost (YoC)" : undefined
            }
            highlight
          />
          <Kpi
            label="Total recebido"
            value={money(received.total)}
            note={[
              filtered ? null : estimatedNote(summary.estimated_total, money),
              received.upcoming === "0.00"
                ? "Só o que já caiu"
                : `A receber: ${money(received.upcoming)}`,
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
          <IncomeAnalysisCard
            currency={currency}
            rate={rate}
            hidden={hidden}
            revision={data}
            events={shown.events}
            picks={picks}
            today={today}
            month={month}
            now={
              <MonthPanel
                month={month}
                today={today}
                money={money}
                hidden={hidden}
                onAnnounced={(ticker) =>
                  onAnnounced(
                    ticker,
                    data.tickers.find((t) => t.ticker === ticker)?.currency ?? currency,
                    mine
                      .filter((e) => names.mainOf(e.ticker) === ticker)
                      .reduce<IncomeEventItem | undefined>(
                        (last, e) => (last && last.pay_date >= e.pay_date ? last : e),
                        undefined,
                      )?.kind,
                  )
                }
              />
            }
            firstIncome={data.events.reduce<string | null>(
              (first, e) => (first === null || e.pay_date < first ? e.pay_date : first),
              null,
            )}
          />

          <OutlookCard
            outlook={upcoming(shown.outlook)}
            thisMonth={upcoming(shown.this_month)}
            // A conferência soma a carteira inteira.
            checked={filtered ? [] : shown.checked}
            events={mine}
            announced={data.announced.filter((a) => keep(a.ticker, a.kind))}
            currency={currency}
            today={today}
            hidden={hidden}
          />

          <IncomeCalendar
            events={mine}
            announced={
              currency === "BRL" ? data.announced.filter((a) => keep(a.ticker, a.kind)) : []
            }
            currency={currency}
            today={today}
            hidden={hidden}
          />

          <PhoneFold title="Histórico mês a mês" hint="Todos os meses, em gráfico e tabela">
            <HistoryCard
              events={shown.events}
              announced={currency === "BRL" ? data.announced : []}
              outlook={[...shown.this_month, ...shown.outlook].filter(
                (m) => m.currency === currency,
              )}
              tickers={shown.tickers}
              picks={picks}
              currency={currency}
              hidden={hidden}
            />
          </PhoneFold>

          <div className="grid gap-6 xl:grid-cols-2">
            <section aria-labelledby="por-ativo" className={CARD}>
              <div>
                <h2 id="por-ativo" className="font-display text-lg font-semibold">
                  Quem mais pagou
                </h2>
                <p className="text-muted text-sm">
                  Nos 12 meses fechados (sem o mês em curso). Yield on cost é o rendimento sobre o
                  que você pagou: proventos ÷ custo do ativo.
                </p>
              </div>
              <TickerRanking tickers={tickers} money={money} hidden={hidden} />
            </section>
            <DependenceCard tickers={tickers} money={money} hidden={hidden} />
          </div>
          <div className="grid items-start gap-6 xl:grid-cols-2">
            {currency === "BRL" && <RealGrowthCard hidden={hidden} />}
            {activePortfolio?.is_main && currency === "BRL" && (
              <BillsCard
                lastTwelve={
                  data.summary.find((s) => s.currency === "BRL")?.last_12_months ?? "0.00"
                }
                yearlyPct={all ? null : (dy ?? yoc)}
                hidden={hidden}
              />
            )}
          </div>

          {activePortfolio?.is_main && currency === "BRL" && (
            <BrokerCheckCard hidden={hidden} onRegistered={onChanged} />
          )}

          <section aria-labelledby="extrato-proventos" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="extrato-proventos" className="font-display text-xl font-semibold">
                Extrato de proventos
              </h2>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Ordem do extrato"
                  value={order}
                  onChange={(event) => setOrder(event.target.value as EventOrder)}
                  className={FIELD_BASE}
                >
                  {Object.entries(ORDERS).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
                <TableDownload
                  hidden={hidden}
                  screen="proventos"
                  what="os proventos"
                  columns={INCOME_COLUMNS}
                  rows={events}
                />
              </div>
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

const ORDERS = {
  new: "Mais novo primeiro",
  old: "Mais antigo primeiro",
  amount: "Maior valor primeiro",
  ticker: "Ativo (A a Z)",
} as const;
type EventOrder = keyof typeof ORDERS;

function orderEvents(events: IncomeEventItem[], order: EventOrder): IncomeEventItem[] {
  if (order === "new") return events; // é a ordem da API
  if (order === "amount") return orderRows(events, (e) => toChartNumber(e.amount), true);
  return orderRows(events, (e) => (order === "ticker" ? e.ticker : e.pay_date), false);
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
                ? "Excluir? Fica 30 dias na Lixeira. Depois, só importando o arquivo de novo e tocando em Trazer de volta."
                : "Excluir? Fica 30 dias na Lixeira."}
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

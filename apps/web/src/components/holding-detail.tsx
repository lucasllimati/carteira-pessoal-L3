"use client";

import { useConfirm } from "@/components/confirm-dialog";
import { useCallback, useState } from "react";

import * as api from "@/lib/api";
import type {
  CdiComparison,
  HoldingDetail as Detail,
  HoldingEntryKind,
  HoldingVsCdi,
} from "@/lib/api";
import { classNameOf } from "@/lib/class-key";
import { describeIndexer, GROSS_ESTIMATE, NET_NOTE, TREASURY_LABEL } from "@/lib/fixed-income";
import { yieldRows } from "@/lib/fixed-overview";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  isNegative,
  toChartNumber,
} from "@/lib/format";
import { entryDeleteQuestion, holdingDeleteQuestion } from "@/lib/holdings";

import { ColumnChart } from "./charts/column-chart";
import { SignedMoney } from "./finance";
import { HoldingGrowthChart } from "./holding-growth";
import { ENTRY_LABEL, HoldingEntryForm, HoldingForm } from "./holding-form";
import { FundQuote } from "./fund-quote";
import { LoadError } from "./load-error";
import { NetEstimateRow } from "./net-estimate";
import { usePortfolio } from "./portfolio-provider";
import { useResource } from "./use-resource";
import { BTN_SECONDARY } from "./ui";
import { Pulse } from "@/components/card";

type Mode = { kind: "view" } | { kind: "entry"; entry: HoldingEntryKind } | { kind: "edit" };

/**
 * Conteúdo da janela de um investimento por valor: resumo, ações (aportar, resgatar,
 * atualizar saldo, encerrar), rendimento dos últimos meses e o extrato de movimentos.
 */
export function HoldingDetail({
  holdingId,
  hidden,
  onChanged,
  onDeleted,
}: {
  holdingId: string;
  hidden: boolean;
  onChanged: () => Promise<void>;
  onDeleted: () => Promise<void>;
}) {
  const { quotes } = usePortfolio();
  const load = useCallback(() => api.getHolding(holdingId, quotes), [holdingId, quotes]);
  const detail = useResource(load);
  const [mode, setMode] = useState<Mode>({ kind: "view" });

  async function changed() {
    setMode({ kind: "view" });
    await Promise.all([detail.reload(), onChanged()]);
  }

  if (detail.state.kind === "loading") {
    return <Pulse label="Carregando o ativo…" className="bg-mist h-48 rounded-2xl" />;
  }
  if (detail.state.kind === "error") {
    return <LoadError message={detail.state.message} onRetry={detail.reload} />;
  }
  const data = detail.state.data;
  if (mode.kind === "entry") {
    return (
      <HoldingEntryForm
        holding={data.holding}
        initialKind={mode.entry}
        onSaved={changed}
        onCancel={() => setMode({ kind: "view" })}
      />
    );
  }
  if (mode.kind === "edit") {
    return (
      <div className="flex flex-col gap-3">
        <HoldingForm holding={data.holding} onSaved={changed} />
        <button
          type="button"
          onClick={() => setMode({ kind: "view" })}
          className={`${BTN_SECONDARY} self-start`}
        >
          Voltar
        </button>
      </div>
    );
  }
  return (
    <DetailView
      data={data}
      hidden={hidden}
      quotes={quotes}
      onAction={(entry) => setMode({ kind: "entry", entry })}
      onEdit={() => setMode({ kind: "edit" })}
      onChanged={changed}
      onDeleted={onDeleted}
    />
  );
}

function DetailView({
  data,
  hidden,
  quotes,
  onAction,
  onEdit,
  onChanged,
  onDeleted,
}: {
  data: Detail;
  hidden: boolean;
  quotes: boolean;
  onAction: (entry: HoldingEntryKind) => void;
  onEdit: () => void;
  onChanged: () => Promise<void>;
  onDeleted: () => Promise<void>;
}) {
  const ask = useConfirm();
  const { holding } = data;
  const money = (value: string) => formatMoney(value, holding.currency, hidden);
  const [error, setError] = useState<string | null>(null);
  async function remove(action: () => Promise<void>, after: () => Promise<void>) {
    setError(null);
    try {
      await action();
      await after();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível excluir.");
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <p className="text-muted -mt-3 text-sm">
        {classNameOf(holding)}
        {holding.institution ? ` · ${holding.institution}` : ""}
        {holding.is_emergency_reserve ? " · Reserva de emergência" : ""}
        {holding.imported ? " · Importado da B3" : ""}
      </p>
      {holding.incomplete && (
        <p className="bg-warn-bg text-warn-ink -mt-2 rounded-xl p-3 text-sm">
          Histórico incompleto: há resgate sem a aplicação correspondente (o extrato começa depois
          dela). O rendimento desse período não é conhecido e não entra no total.
        </p>
      )}
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-5">
          <dl className="grid grid-cols-2 gap-3">
            <div className="bg-panel text-on-panel col-span-2 rounded-2xl p-4">
              <dt className="text-on-panel-muted text-sm">
                {holding.closed ? "Encerrado" : "Valor atual"}
              </dt>
              <dd className="font-display text-3xl font-semibold tabular-nums">
                {money(holding.current_value)}
              </dd>
              <dd className="text-on-panel-muted mt-1 text-xs">
                {holding.as_of
                  ? `Último saldo informado em ${formatDate(holding.as_of)}`
                  : "Sem saldo informado: valor = aportes − resgates."}
              </dd>
            </div>
            <div className="bg-mist rounded-2xl p-4">
              <dt className="text-muted text-sm">Rendimento</dt>
              <dd className="mt-1">
                <SignedMoney
                  amount={holding.yield_amount}
                  currency={holding.currency}
                  hidden={hidden}
                />
              </dd>
              {holding.yield_pct !== null && (
                <dd className="text-muted text-xs tabular-nums">
                  {formatPercent(holding.yield_pct, hidden)} sobre o aplicado
                </dd>
              )}
            </div>
            <div className="bg-mist rounded-2xl p-4">
              <dt className="text-muted text-sm">Aportes e resgates</dt>
              <dd className="mt-1 text-sm tabular-nums">
                + {money(holding.deposits)}
                <br />− {money(holding.withdrawals)}
              </dd>
            </div>
          </dl>

          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => onAction("balance")} className={BTN_SECONDARY}>
              Atualizar saldo
            </button>
            <button type="button" onClick={() => onAction("deposit")} className={BTN_SECONDARY}>
              Aportar
            </button>
            <button type="button" onClick={() => onAction("withdrawal")} className={BTN_SECONDARY}>
              Resgatar
            </button>
            <button type="button" onClick={onEdit} className={BTN_SECONDARY}>
              Editar
            </button>
          </div>

          {(holding.indexer || holding.treasury) && !holding.closed && (
            <Curve data={data} hidden={hidden} quotes={quotes} />
          )}

          {holding.fund && !holding.closed && (
            <FundQuote
              holding={holding}
              hidden={hidden}
              quotes={quotes}
              onSave={(value, day) =>
                remove(async () => {
                  await api.addHoldingEntry(holding.id, {
                    entry_date: day,
                    kind: "balance",
                    amount: value,
                  });
                }, onChanged)
              }
            />
          )}

          {!holding.indexer &&
            !holding.closed &&
            holding.currency === "BRL" &&
            (holding.asset_class === "renda_fixa" || holding.asset_class === "tesouro") && (
              <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm">
                <p className="max-w-prose">
                  Informe a taxa (por exemplo, 110% do CDI ou IPCA + 6%) para ver quanto deveria
                  valer hoje e no vencimento, num gráfico ao lado do valor real.
                </p>
                <button type="button" onClick={onEdit} className={BTN_SECONDARY}>
                  Informar a taxa
                </button>
              </div>
            )}

          {data.vs_cdi && <VsCdi comparison={data.vs_cdi} hidden={hidden} />}
        </div>
        <div className="flex min-w-0 flex-col gap-5">
          {data.growth && (
            <HoldingGrowthChart
              growth={data.growth}
              currency={holding.currency}
              hidden={hidden}
              bond={holding.treasury?.bond}
            />
          )}

          <MonthYields months={data.monthly} currency={holding.currency} hidden={hidden} />

          <section aria-labelledby="movimentos" className="flex flex-col gap-2">
            <h3 id="movimentos" className="font-semibold">
              Movimentos
            </h3>
            {data.entries.length === 0 ? (
              <p className="text-muted text-sm">
                Nenhum movimento ainda. Informe o saldo de hoje para começar a acompanhar.
              </p>
            ) : (
              <ul className="divide-line divide-y text-sm">
                {data.entries.map((entry) => (
                  <li key={entry.id} className="flex items-center justify-between gap-3 py-2">
                    <span>
                      <span className="font-medium">{ENTRY_LABEL[entry.kind]}</span>
                      <span className="text-muted"> · {formatDate(entry.entry_date)}</span>
                      {entry.imported && <span className="text-muted"> · B3</span>}
                    </span>
                    <span className="flex items-center gap-3">
                      {entry.kind !== "close" && (
                        <span className="tabular-nums">{money(entry.amount)}</span>
                      )}
                      <button
                        type="button"
                        aria-label={`Excluir ${ENTRY_LABEL[entry.kind].toLowerCase()} de ${formatDate(entry.entry_date)}`}
                        onClick={() => {
                          void ask(entryDeleteQuestion(entry.imported), {
                            confirmLabel: "Excluir",
                          }).then((yes) => {
                            if (yes)
                              void remove(
                                () => api.deleteHoldingEntry(holding.id, entry.id),
                                onChanged,
                              );
                          });
                        }}
                        className="text-muted hover:text-loss focus-visible:outline-brand rounded-full px-2 py-1 text-xs font-semibold focus-visible:outline-2"
                      >
                        Excluir
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <div className="border-line flex flex-wrap items-center justify-between gap-3 border-t pt-4">
        {!holding.closed ? (
          <button
            type="button"
            onClick={() => onAction("close")}
            className="text-muted hover:text-ink text-sm font-semibold underline-offset-4 hover:underline"
          >
            Encerrar investimento
          </button>
        ) : (
          <span />
        )}
        <button
          type="button"
          onClick={() => {
            void ask(holdingDeleteQuestion(holding), {
              confirmLabel: "Excluir",
              title: "Excluir investimento",
            }).then((yes) => {
              if (yes) void remove(() => api.deleteHolding(holding.id), onDeleted);
            });
          }}
          className="text-loss text-sm font-semibold underline-offset-4 hover:underline"
        >
          Excluir investimento
        </button>
      </div>
    </div>
  );
}

/** Quanto rendeu em cada mês com saldo: colunas a partir de dois meses, e sempre a lista. */
function MonthYields({
  months,
  currency,
  hidden,
}: {
  months: Detail["monthly"];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const known = months.filter((month) => month.known);
  if (known.length === 0) return null;
  const drawn = known.slice(-12);
  // Mês com perda não cabe em colunas que sobem: aí fica só a lista.
  const draws = drawn.length > 1 && drawn.every((month) => !isNegative(month.amount));
  return (
    <section aria-labelledby="rendeu-mes" className="flex flex-col gap-2">
      <h3 id="rendeu-mes" className="font-semibold">
        Rendimento por mês
      </h3>
      {draws && (
        <ColumnChart
          ariaLabel="Rendimento de cada mês"
          heightClass="h-36"
          hidden={hidden}
          table={false}
          series={[{ name: "Rendeu", colorClass: "bg-series-1" }]}
          formatTick={(value) => formatCompactMoney(value, currency, hidden)}
          columns={drawn.map((month) => ({
            key: month.month,
            label: formatMonth(month.month),
            title: formatMonthLong(month.month),
            values: [toChartNumber(month.amount)],
            texts: [formatMoney(month.amount, currency, hidden)],
          }))}
        />
      )}
      <ul className="divide-line divide-y text-sm">
        {known
          .slice(-6)
          .reverse()
          .map((month) => (
            <li key={month.month} className="flex items-baseline justify-between gap-3 py-2">
              <span className="inline-block first-letter:uppercase">
                {formatMonthLong(month.month)}
              </span>
              <span className="flex items-baseline gap-2">
                <SignedMoney amount={month.amount} currency={currency} hidden={hidden} />
                {month.pct !== null && (
                  <span className="text-muted text-xs tabular-nums">
                    {formatPercent(month.pct, hidden)}
                  </span>
                )}
              </span>
            </li>
          ))}
      </ul>
    </section>
  );
}

/** Rendimento contra o CDI nos mesmos dias: último período entre saldos e 12 meses. */
function VsCdi({ comparison, hidden }: { comparison: HoldingVsCdi; hidden: boolean }) {
  const rows: [string, CdiComparison][] = [];
  if (comparison.last) rows.push(["Último período", comparison.last]);
  if (comparison.twelve_months) rows.push(["12 meses", comparison.twelve_months]);
  return (
    <section aria-labelledby="vs-cdi" className="bg-mist flex flex-col gap-2 rounded-2xl p-4">
      <h3 id="vs-cdi" className="font-semibold">
        Comparado ao CDI
      </h3>
      <dl className="flex flex-col gap-2 text-sm">
        {rows.map(([label, item]) => (
          <div key={label} className="flex flex-wrap items-baseline justify-between gap-x-3">
            <dt className="text-muted">
              {label} ({formatDate(item.start)} a {formatDate(item.end)})
            </dt>
            <dd className="tabular-nums">
              {hidden ? (
                "••"
              ) : (
                <>
                  <span className="font-semibold">
                    {item.pct_of_cdi === null ? "—" : `${formatNumberPct(item.pct_of_cdi)} do CDI`}
                  </span>
                  <span className="text-muted">
                    {" "}
                    · rendeu {formatNumberPct(item.yield_pct)}, CDI {formatNumberPct(item.cdi_pct)}
                  </span>
                </>
              )}
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-muted text-xs">
        CDI do Banco Central nos mesmos dias, de um saldo informado ao seguinte.
      </p>
    </section>
  );
}

function formatNumberPct(value: string): string {
  return `${formatPercent(value).replace("+", "")}`;
}

/**
 * Valor de hoje pelo Tesouro (com as cotações ligadas) e a projeção na curva até o
 * vencimento, sempre como estimativa bruta, antes do IR, com as premissas à vista.
 */
function Curve({ data, hidden, quotes }: { data: Detail; hidden: boolean; quotes: boolean }) {
  const { holding, premises } = data;
  const money = (value: string) => formatMoney(value, holding.currency, hidden);
  const projection = holding.projection;
  const quote = holding.treasury_quote;
  const perMonth = yieldRows([holding]).rows.at(0);
  const notes: string[] = [];
  if (holding.indexer) {
    const annual = projection?.annual_pct
      ? ` ≈ ${formatNumberPct(projection.annual_pct)} ao ano`
      : "";
    notes.push(`${describeIndexer(holding.indexer)}${annual}.`);
  }
  if (premises?.cdi_annual_pct) {
    notes.push(
      `Premissa do CDI: ${formatNumberPct(premises.cdi_annual_pct)} ao ano (média dos ${premises.cdi_days} dias com CDI publicado nos últimos 30 dias; nos dias passados vale o CDI de cada dia).`,
    );
  }
  if (premises?.selic_annual_pct) {
    notes.push(
      `Premissa da Selic: ${formatNumberPct(premises.selic_annual_pct)} ao ano (média dos ${premises.selic_days} dias com Selic publicada nos últimos 30 dias; nos dias passados vale a Selic de cada dia).`,
    );
  }
  if (premises?.ipca_12m_pct) {
    const until = premises.ipca_until ? formatMonthLong(premises.ipca_until) : "o último mês";
    notes.push(
      `Premissa do IPCA: ${formatNumberPct(premises.ipca_12m_pct)} ao ano (12 meses até ${until}; nos meses passados vale o IPCA de cada mês).`,
    );
  }
  if (holding.indexer)
    notes.push("Aqui a conta parte do último saldo informado; 252 dias úteis por ano.");
  const hasNet = Boolean(projection?.net_today || projection?.net_at_maturity);
  return (
    <section aria-labelledby="curva" className="bg-mist flex flex-col gap-2 rounded-2xl p-4">
      <h3 id="curva" className="font-semibold">
        Projeção na curva
      </h3>
      <p className="text-muted text-xs font-semibold">{GROSS_ESTIMATE}</p>
      <dl className="flex flex-col gap-2 text-sm">
        {holding.treasury && (
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <dt className="text-muted">Valor de hoje pelo Tesouro</dt>
            <dd className="tabular-nums">
              {quote ? (
                <>
                  <span className="font-semibold">{money(quote.value)}</span>
                  <span className="text-muted block text-xs">
                    PU de resgate {money(quote.unit_price)} em {formatDate(quote.base_date)} ×{" "}
                    {hidden ? "••" : holding.treasury.quantity.replace(".", ",")} títulos (
                    {TREASURY_LABEL[holding.treasury.bond]})
                  </span>
                </>
              ) : (
                <span className="text-muted">
                  {quotes
                    ? "Sem preço público para este título e vencimento."
                    : "Ligue as cotações para buscar o preço do Tesouro."}
                </span>
              )}
            </dd>
          </div>
        )}
        {projection?.value_today && (
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <dt className="text-muted">Na curva hoje</dt>
            <dd className="font-semibold tabular-nums">{money(projection.value_today)}</dd>
          </div>
        )}
        {perMonth && (
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <dt className="text-muted">Deve render por mês</dt>
            <dd className="font-semibold tabular-nums">cerca de {money(perMonth.month)}</dd>
          </div>
        )}
        {projection?.net_today && (
          <NetEstimateRow
            label="Líquido estimado hoje (na curva)"
            net={projection.net_today}
            currency={holding.currency}
            hidden={hidden}
          />
        )}
        {projection?.at_maturity && holding.maturity_date && (
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <dt className="text-muted">No vencimento ({formatDate(holding.maturity_date)})</dt>
            <dd className="font-semibold tabular-nums">{money(projection.at_maturity)}</dd>
          </div>
        )}
        {projection?.net_at_maturity && (
          <NetEstimateRow
            label="Líquido estimado no vencimento"
            net={projection.net_at_maturity}
            currency={holding.currency}
            hidden={hidden}
          />
        )}
      </dl>
      {holding.indexer && !projection && (
        <p className="text-muted text-sm">
          Sem projeção agora: falta a premissa (CDI ou IPCA indisponível) ou um valor para projetar.
        </p>
      )}
      {projection &&
        !projection.net_today &&
        !projection.net_at_maturity &&
        holding.asset_class === "renda_fixa" &&
        !holding.tax_regime && (
          <p className="text-muted text-xs">
            Informe a tributação no cadastro (Editar) para ver também o líquido estimado.
          </p>
        )}
      {(notes.length > 0 || hasNet) && (
        <details className="text-muted text-xs">
          <summary className="cursor-pointer py-1 font-medium">Como a conta é feita</summary>
          {hasNet && <p>{NET_NOTE}</p>}
          {notes.length > 0 && <p className="mt-2">{notes.join(" ")}</p>}
        </details>
      )}
    </section>
  );
}

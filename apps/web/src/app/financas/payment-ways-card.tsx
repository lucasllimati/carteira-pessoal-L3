"use client";

import { useCallback } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_LINK, CARD, CARD_TITLE, KPI_1, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { progressPercent, toCents } from "@/lib/decimal";
import { type FinanceCategory, shiftMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { shareOf } from "@/lib/insights-month";
import { savedOf, waysOf } from "@/lib/payment-ways";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import type { OpenEntries } from "./finance-view";
import { WayEntries } from "./way-entries";

type Common = {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onEntries: OpenEntries;
};

/** Por onde saiu o dinheiro do mês: cartão, Pix, boleto, e o que foi investido. */
export function PaymentWaysCard({ month, ...common }: Common & { month: string }) {
  const load = useCallback(async () => {
    const data = await whenFree(() => api.getPaymentWays(month));
    // Um extra: se falhar, a tela só não compara.
    const before = await whenFree(() => api.getPaymentWays(shiftMonth(month, -1))).catch(
      () => null,
    );
    return { data, before };
  }, [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-96 animate-pulse rounded-2xl">
        <span className="sr-only">Vendo por onde saiu o dinheiro…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <PaymentWaysList {...state.data} month={month} onChanged={reload} {...common} />;
}

const isZero = (value: string) => toCents(value) === BigInt(0);

export function PaymentWaysList({
  data,
  before = null,
  month,
  onChanged,
  accounts,
  categories,
  hidden,
  onEntries,
}: Common & {
  data: api.PaymentWays;
  /** O mês anterior inteiro. */
  before?: api.PaymentWays | null;
  month: string;
  onChanged: () => Promise<void>;
}) {
  const spent = waysOf(data, accounts);
  const stored = savedOf(data, categories, accounts);
  const last = before && waysOf(before, accounts);
  const lastWay = new Map(last?.groups.map((g) => [g.way, g.total]));
  const than = formatMonthLong(shiftMonth(month, -1));
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[2fr_1fr]">
      <section aria-labelledby="por-onde-saiu" className={CARD}>
        <div>
          <h2 id="por-onde-saiu" className={CARD_TITLE}>
            Por onde saiu o dinheiro
          </h2>
          <p className={`${KPI_1} mt-1`}>{money(spent.total)}</p>
          {last && last.groups.length > 0 && (
            <p className="text-muted text-sm">
              Em {than}, o mês inteiro: {money(last.total)}
            </p>
          )}
          <p className={SUBTITLE}>
            Seus gastos do mês pela forma de pagamento. A compra no cartão conta no mês da compra; o
            pagamento da fatura não conta de novo.
          </p>
        </div>
        {spent.groups.length === 0 && <p className="text-muted text-sm">Nenhum gasto neste mês.</p>}
        <ul className="flex flex-col gap-3">
          {spent.groups.map((group) => (
            <li key={group.way}>
              <details open={group.way === "card"}>
                <summary className="focus-visible:outline-brand flex min-h-11 cursor-pointer flex-wrap items-center gap-x-2 text-sm focus-visible:outline-2">
                  <span className="font-semibold">{group.label}</span>
                  <span className="ml-auto font-semibold tabular-nums">{money(group.total)}</span>
                  {!hidden && (
                    <span className="text-muted w-11 text-right tabular-nums">
                      {shareOf(group.total, spent.total)}%
                    </span>
                  )}
                  <span
                    aria-hidden="true"
                    className="bg-mist mt-1 h-2 basis-full overflow-hidden rounded-full"
                  >
                    <span
                      className="bg-series-1 block h-full rounded-full"
                      style={{
                        width: `${hidden ? 0 : progressPercent(group.total, spent.total)}%`,
                      }}
                    />
                  </span>
                </summary>
                {last && last.groups.length > 0 && (
                  <p className="text-muted pl-4 text-xs">
                    Em {than}: {money(lastWay.get(group.way) ?? "0.00")}
                  </p>
                )}
                <ul className="divide-line divide-y pl-4">
                  {group.accounts.map((account) => (
                    <li key={account.id}>
                      <div className="flex items-center justify-between gap-3 py-2 text-sm">
                        <span className="min-w-0">
                          <span className="block font-medium break-words">
                            {account.name}
                            {account.bank && <span className="text-muted"> · {account.bank}</span>}
                          </span>
                          <span className="text-muted block">
                            {count(account.count, "lançamento")}
                            {group.way === "card" &&
                              !isZero(account.installments) &&
                              ` · à vista ${money(account.atOnce)} · parcelas ${money(account.installments)}`}
                          </span>
                        </span>
                        <span className="flex shrink-0 flex-col items-end">
                          <span className="tabular-nums">{money(account.total)}</span>
                          {group.way === "card" && (
                            <button
                              type="button"
                              onClick={() => onEntries({ account: account.id })}
                              className={BTN_LINK}
                            >
                              Ver<span className="sr-only"> os lançamentos de {account.name}</span>
                            </button>
                          )}
                        </span>
                      </div>
                      {account.entries.length > 0 && (
                        <details>
                          <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center text-sm font-medium focus-visible:outline-2">
                            Ver e trocar a forma
                            <span className="sr-only">
                              {" "}
                              dos lançamentos de {account.name} em {group.label}
                            </span>
                          </summary>
                          <WayEntries
                            entries={account.entries}
                            account={account.id}
                            month={month}
                            hidden={hidden}
                            onEntries={onEntries}
                            onChanged={onChanged}
                          />
                        </details>
                      )}
                    </li>
                  ))}
                </ul>
                {group.way === "other" && (
                  <p className="text-muted pt-1 pl-4 text-xs">
                    O texto do extrato não diz se foi Pix, boleto ou débito, ou você lançou à mão.
                    Abra e diga a forma de cada um.
                  </p>
                )}
              </details>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="investido-no-mes" className={CARD}>
        <div>
          <h2 id="investido-no-mes" className={CARD_TITLE}>
            Investido ou guardado
          </h2>
          <p className={`${KPI_1} mt-1`}>{money(stored.saved)}</p>
          <p className={SUBTITLE}>
            Não é gasto: o dinheiro continua seu. Falta algum? Abra o lançamento e escolha a
            categoria do investimento ou a conta da corretora.
            {!isZero(stored.returned) && ` Voltaram ${money(stored.returned)} em resgates.`}
          </p>
        </div>
        {stored.groups.length > 0 && (
          <ul className="divide-line divide-y text-sm">
            {stored.groups.map((group) => (
              <li key={group.id} className="flex items-center justify-between gap-3 py-2">
                <button
                  type="button"
                  onClick={() =>
                    onEntries(
                      group.broker ? { account: group.id, month } : { category: group.id, month },
                    )
                  }
                  className={`${BTN_LINK} min-w-0 text-left break-words`}
                >
                  {group.name}
                </button>
                <span className="shrink-0 text-right tabular-nums">
                  {money(group.saved)}
                  {!isZero(group.returned) && (
                    <span className="text-muted block">voltou {money(group.returned)}</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

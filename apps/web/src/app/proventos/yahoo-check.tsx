"use client";

import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { ShowMore } from "@/components/show-more";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD_BASE, LABEL, NOTICE } from "@/components/ui";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import {
  CHECK_PERIODS,
  CHECK_STATUS_LABEL,
  checkSummary,
  fixableItems,
  historyMessage,
  missingItems,
  WHOLE_HISTORY,
} from "@/lib/income-check";

type Action = "add" | "fix";
type State =
  | { kind: "idle" }
  | { kind: "busy"; saving: boolean }
  | { kind: "done"; result: api.IncomeCheck; months: number; saved: string | null }
  | { kind: "error"; message: string };

const PAGE = 20;

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/**
 * Conferência com o Yahoo (opt-in): compara os proventos lançados com o histórico de
 * dividendos do Yahoo e lista o que falta, o que sobra e o que tem valor diferente. Com
 * um segundo clique (ADR 0025), lança o que falta como estimado e passa para "por cota" o
 * rendimento de FII lançado à mão com total fixo, linha a linha. Só os códigos dos ativos saem.
 */
export function YahooCheckPanel({ onDone }: { onDone: () => Promise<void> }) {
  const { hidden, retry } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "idle" });
  const [months, setMonths] = useState(WHOLE_HISTORY);
  const [asking, setAsking] = useState<Action | null>(null);
  const [limit, setLimit] = useState(PAGE);
  // As correções que a pessoa desmarcou na confirmação.
  const [left, setLeft] = useState<ReadonlySet<string>>(new Set());

  const attempt = async (saving: boolean, work: () => Promise<void>) => {
    setAsking(null);
    setState({ kind: "busy", saving });
    try {
      await work();
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        await retry();
        return;
      }
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Não foi possível conferir agora.",
      });
    }
  };

  const check = async (period: number, saved: string | null) => {
    const result = await api.checkIncomeWithYahoo(period);
    setLimit(PAGE);
    setLeft(new Set());
    setState({ kind: "done", result, months: period, saved });
  };

  const run = () => attempt(false, () => check(months, null));

  const apply = (action: Action, period: number, fix: string[]) =>
    attempt(true, async () => {
      const result = await api.applyYahooHistory({
        months: period,
        add_missing: action === "add",
        fix: action === "fix" ? fix : [],
      });
      const saved = historyMessage(result);
      await onDone();
      try {
        await check(period, saved);
      } catch (error) {
        if (error instanceof api.UnauthorizedError) throw error;
        // Já gravou: a nova conferência falhar não pode parecer que nada aconteceu.
        setState({ kind: "error", message: `${saved} A nova conferência falhou: tente de novo.` });
      }
    });

  const busy = state.kind === "busy";
  const items = state.kind === "done" ? state.result.items : [];
  const missing = missingItems(items);
  // O teto da API por pedido; o resto aparece de novo na conferência seguinte.
  const fixable = fixableItems(items).slice(0, 1000);
  const chosen = fixable.map((item) => item.fix_id ?? "").filter((id) => !left.has(id));

  const toggle = (id: string) => {
    const next = new Set(left);
    if (!next.delete(id)) next.add(id);
    setLeft(next);
  };

  return (
    <section
      aria-labelledby="conferir-yahoo"
      className="bg-surface flex flex-col gap-3 rounded-2xl p-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-prose">
          <h2 id="conferir-yahoo" className="font-semibold">
            Conferir com o Yahoo
          </h2>
          <p className="text-muted text-sm">
            Compara os proventos lançados com o histórico do Yahoo Finance, pela quantidade que você
            tinha em cada data, e mostra o que falta, o que sobra e o que tem valor diferente. Envia
            só os códigos dos ativos. Nada muda até você pedir.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className={LABEL}>
            Período
            <select
              value={months}
              disabled={busy}
              onChange={(event) => setMonths(Number(event.target.value))}
              className={FIELD_BASE}
            >
              {CHECK_PERIODS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => void run()}
            disabled={busy}
            className={BTN_SECONDARY}
          >
            {busy ? (state.saving ? "Gravando…" : "Conferindo…") : "Conferir com o Yahoo"}
          </button>
        </div>
      </div>
      <p
        role="status"
        className={`text-sm empty:hidden ${state.kind === "error" ? "text-loss" : "text-ink"}`}
      >
        {state.kind === "error" ? state.message : ""}
        {state.kind === "done"
          ? [state.saved, checkSummary(state.result)].filter(Boolean).join(" ")
          : ""}
      </p>
      {state.kind === "done" && (missing.length > 0 || fixable.length > 0) && (
        <div className={`${NOTICE} flex flex-col gap-3`}>
          {asking === null ? (
            <>
              <p>
                O app pode acertar por você, com o valor por cota do Yahoo. Depois disso, o total
                acompanha as suas compras e vendas.
              </p>
              <div className="flex flex-wrap gap-3">
                {missing.length > 0 && (
                  <button type="button" onClick={() => setAsking("add")} className={BTN_PRIMARY}>
                    Lançar {count(missing.length, "que falta", "que faltam")}
                  </button>
                )}
                {fixable.length > 0 && (
                  <button type="button" onClick={() => setAsking("fix")} className={BTN_SECONDARY}>
                    Corrigir {count(fixable.length, "de total fixo", "de total fixo")}
                  </button>
                )}
              </div>
            </>
          ) : (
            <>
              <p>
                {asking === "add"
                  ? `Lançar ${count(missing.length, "provento que falta", "proventos que faltam")} como estimado? O Yahoo não informa o dia do pagamento (usamos a data-ex) nem o imposto retido, então o valor pode ser maior que o recebido. Estimados ficam fora das linhas do Imposto de renda.`
                  : "Trocar o total que você digitou pelo cálculo por cota? Não há desfazer: confira e desmarque o que já estava certo."}
              </p>
              {asking === "fix" && (
                <ul className="flex max-h-72 flex-col overflow-y-auto" aria-label="O que muda">
                  {fixable.map((item) => {
                    const id = item.fix_id ?? "";
                    return (
                      <li key={id}>
                        <label className="flex min-h-11 items-center gap-3 sm:min-h-9">
                          <input
                            type="checkbox"
                            checked={!left.has(id)}
                            onChange={() => toggle(id)}
                            className="accent-brand size-4 shrink-0"
                          />
                          <span className="tabular-nums">
                            <span className="font-semibold">{item.ticker}</span>, pago em{" "}
                            {formatDate(item.pay_date ?? "")}: de{" "}
                            {formatMoney(item.recorded ?? "0", item.currency, hidden)} para{" "}
                            {formatMoney(item.expected ?? "0", item.currency, hidden)}
                          </span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  autoFocus
                  disabled={asking === "fix" && chosen.length === 0}
                  onClick={() => void apply(asking, state.months, chosen)}
                  className={BTN_PRIMARY}
                >
                  {asking === "add" ? "Sim, lançar" : `Corrigir ${chosen.length}`}
                </button>
                <button type="button" onClick={() => setAsking(null)} className={BTN_SECONDARY}>
                  Cancelar
                </button>
              </div>
            </>
          )}
          <p className="text-muted text-xs">
            Comprou um ativo novo depois? Rode a conferência de novo para trazer os proventos dele.
          </p>
        </div>
      )}
      {state.kind === "done" && items.length > 0 && (
        <>
          <div
            role="region"
            tabIndex={0}
            aria-label="Diferenças com o Yahoo"
            className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
          >
            <table className="w-full min-w-[36rem] text-left text-sm">
              <caption className="sr-only">
                Diferenças entre os proventos lançados e o Yahoo
              </caption>
              <thead className="text-muted text-xs">
                <tr>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Situação
                  </th>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Ativo
                  </th>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Data-ex / pagamento
                  </th>
                  <th scope="col" className="py-1 pr-3 text-right font-medium">
                    Pelo Yahoo
                  </th>
                  <th scope="col" className="py-1 text-right font-medium">
                    Lançado
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.slice(0, limit).map((item, index) => (
                  <tr
                    key={`${item.ticker}-${item.ex_date ?? item.pay_date}-${index}`}
                    className="border-line border-t"
                  >
                    <td className="py-1.5 pr-3 font-medium">
                      {CHECK_STATUS_LABEL[item.status]}
                      {item.fix_id && (
                        <span className="text-muted block text-xs font-normal">
                          dá para corrigir
                        </span>
                      )}
                    </td>
                    <td className="py-1.5 pr-3">{item.ticker}</td>
                    <td className="py-1.5 pr-3">
                      {item.ex_date && <span className="block">ex {formatDate(item.ex_date)}</span>}
                      {item.pay_date && (
                        <span className="text-muted block text-xs">
                          pago {formatDate(item.pay_date)}
                        </span>
                      )}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {item.expected ? formatMoney(item.expected, item.currency, hidden) : "—"}
                      {item.quantity && item.per_share && (
                        <span className="text-muted block text-xs">
                          {formatQuantity(item.quantity, hidden)} ×{" "}
                          {hidden ? "•••" : item.per_share.replace(".", ",")}
                        </span>
                      )}
                    </td>
                    <td className="py-1.5 text-right tabular-nums">
                      {item.recorded ? formatMoney(item.recorded, item.currency, hidden) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {items.length > limit && (
            <ShowMore remaining={items.length - limit} onClick={() => setLimit(limit + PAGE * 5)} />
          )}
          <p className="text-muted text-xs">{state.result.disclaimer}</p>
        </>
      )}
    </section>
  );
}

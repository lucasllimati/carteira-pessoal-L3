"use client";

import { useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { ShowMore } from "@/components/show-more";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD_BASE, LABEL, NOTICE } from "@/components/ui";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { syncMessage } from "@/lib/income-auto";
import {
  CHECK_PERIODS,
  CHECK_STATUS_LABEL,
  checkSummary,
  chosenDates,
  dateKey,
  fixableItems,
  historyMessage,
  missingItems,
  WHOLE_HISTORY,
} from "@/lib/income-check";

type Action = "add" | "fix" | "dates";
type State =
  | { kind: "idle" }
  | { kind: "busy"; saving: boolean }
  | { kind: "done"; result: api.IncomeCheck; months: number; saved: string | null }
  | { kind: "error"; message: string };

const PAGE = 20;

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/**
 * "Buscar proventos" (opt-in a cada clique; só os códigos dos ativos saem). Um clique só:
 * primeiro a B3 (ADR 0011), que lança os anunciados como estimados e dá a data com aos
 * proventos do extrato; depois o histórico do Yahoo (ADR 0025), que cobre o que a B3 não
 * tem (exterior, BDRs, papéis antigos) e lista o que falta, o que sobra e o que tem valor
 * diferente. Nada do Yahoo grava sem uma confirmação: lança o que falta como estimado,
 * passa para "por cota" o rendimento de FII de total fixo e completa a data com dos
 * lançamentos reais que vieram sem ela, tudo linha a linha, com o antes e o depois.
 */
export function IncomeSearchPanel({ onDone }: { onDone: () => Promise<void> }) {
  const { hidden, retry } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "idle" });
  const [months, setMonths] = useState(WHOLE_HISTORY);
  const [asking, setAsking] = useState<Action | null>(null);
  const [limit, setLimit] = useState(PAGE);
  // O que a pessoa desmarcou na confirmação (ids de correção e chaves de data com).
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

  // A B3 que falhe não impede o Yahoo: o motivo entra no resumo. Sessão expirada, sim.
  const searchB3 = async () => {
    try {
      return `B3: ${syncMessage(await api.syncAutoIncome())}`;
    } catch (error) {
      if (error instanceof api.UnauthorizedError) throw error;
      return `B3: ${error instanceof Error ? error.message : "não foi possível buscar agora."}`;
    }
  };

  const run = () =>
    attempt(false, async () => {
      const fromB3 = await searchB3();
      await onDone();
      try {
        await check(months, fromB3);
      } catch (error) {
        if (error instanceof api.UnauthorizedError) throw error;
        setState({ kind: "error", message: `${fromB3} A busca no Yahoo falhou: tente de novo.` });
      }
    });

  const apply = (action: Action, period: number, fix: string[], dated: api.DatedChoice[]) =>
    attempt(true, async () => {
      const result = await api.applyYahooHistory({
        months: period,
        add_missing: action === "add",
        fix: action === "fix" ? fix : [],
        dated: action === "dates" ? dated : [],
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
  const dates = state.kind === "done" ? state.result.dates : [];
  const datesChosen = chosenDates(dates, left);

  const toggle = (id: string) => {
    const next = new Set(left);
    if (!next.delete(id)) next.add(id);
    setLeft(next);
  };

  return (
    <section
      aria-labelledby="buscar-proventos"
      className="bg-surface flex flex-col gap-3 rounded-2xl p-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-prose">
          <h2 id="buscar-proventos" className="font-semibold">
            Buscar proventos
          </h2>
          <p className="text-muted text-sm">
            Busca na B3 os proventos anunciados e estima o valor pela quantidade que você tinha na
            data com (o último dia em que era preciso ter o ativo para receber; JCP já com o IR
            retido). Depois compara com o histórico do Yahoo Finance o que a B3 não cobre (exterior,
            BDRs, papéis antigos) e mostra o que falta, o que sobra e o que tem valor diferente.
            Envia só os códigos dos ativos. A busca na B3 lança os estimados, que ficam fora das
            linhas do Imposto de renda; o que vem do Yahoo só entra depois da sua confirmação.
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
            {busy ? (state.saving ? "Gravando…" : "Buscando…") : "Buscar proventos"}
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
      {state.kind === "done" && (missing.length > 0 || fixable.length > 0 || dates.length > 0) && (
        <div className={`${NOTICE} flex flex-col gap-3`}>
          {asking === null ? (
            <>
              <p>
                O app pode acertar por você, com os dados do Yahoo. Nada muda sem a sua confirmação.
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
                {dates.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setAsking("dates")}
                    className={BTN_SECONDARY}
                  >
                    Completar {count(dates.length, "data com", "datas com")}
                  </button>
                )}
              </div>
            </>
          ) : (
            <>
              <p>
                {asking === "add"
                  ? `Lançar ${count(missing.length, "provento que falta", "proventos que faltam")} como estimado? O dia do pagamento só vem para ativos dos EUA, e se a chave da Massive estiver configurada (os códigos desses ativos são enviados a ela); nos outros usamos a data-ex. O imposto retido não vem. Em dólar, já descontamos os 30% que os EUA retêm de quem mora no Brasil; em reais, o valor pode ser maior que o recebido. Estimados ficam fora das linhas do Imposto de renda. Depois disso, o total acompanha as suas compras e vendas.`
                  : asking === "fix"
                    ? "Trocar o total que você digitou pelo cálculo por cota? Não há desfazer: confira e desmarque o que já estava certo."
                    : "Completar a data com destes proventos? Só a data com muda: o valor, o dia do pagamento e o imposto retido ficam como estão. O Yahoo informa a data-ex e a data com é o último pregão antes dela; cada data só aparece quando o valor que você recebeu bate com ela. Desmarque o que não parecer certo."}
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
              {asking === "dates" && (
                <ul className="flex max-h-72 flex-col overflow-y-auto" aria-label="O que muda">
                  {dates.map((change) => {
                    const key = dateKey(change);
                    return (
                      <li key={key}>
                        <label className="flex min-h-11 items-center gap-3 py-1 sm:min-h-9">
                          <input
                            type="checkbox"
                            checked={!left.has(key)}
                            onChange={() => toggle(key)}
                            className="accent-brand size-4 shrink-0"
                          />
                          <span className="tabular-nums">
                            <span className="font-semibold">{change.ticker}</span>, pago em{" "}
                            {formatDate(change.pay_date)}: sem data com, passa a ter data com{" "}
                            {formatDate(change.com_date)}
                            <span className="text-muted block text-xs">
                              data-ex {formatDate(change.ex_date)};{" "}
                              {formatQuantity(change.quantity, hidden)} na data com ×{" "}
                              {hidden ? "•••" : change.per_share.replace(".", ",")} por cota ={" "}
                              {formatMoney(
                                change.gross ?? change.expected,
                                change.currency,
                                hidden,
                              )}
                              {change.gross &&
                                `, menos os 30% dos EUA = ${formatMoney(change.expected, change.currency, hidden)}`}
                            </span>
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
                  disabled={
                    (asking === "fix" && chosen.length === 0) ||
                    (asking === "dates" && datesChosen.length === 0)
                  }
                  onClick={() => void apply(asking, state.months, chosen, datesChosen)}
                  className={BTN_PRIMARY}
                >
                  {asking === "add"
                    ? "Sim, lançar"
                    : asking === "fix"
                      ? `Corrigir ${chosen.length}`
                      : `Completar ${dates.filter((c) => !left.has(dateKey(c))).length}`}
                </button>
                <button type="button" onClick={() => setAsking(null)} className={BTN_SECONDARY}>
                  Cancelar
                </button>
              </div>
            </>
          )}
          <p className="text-muted text-xs">
            Comprou um ativo novo depois? Busque os proventos de novo para trazer os dele.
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
                      {item.gross && (
                        <span className="text-muted block text-xs">
                          bruto {formatMoney(item.gross, item.currency, hidden)}, menos os 30% dos
                          EUA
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

"use client";

import { useCallback, useEffect, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { BTN_LINK } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetHistoryRow } from "@/lib/api";
import {
  countHistory,
  filterHistory,
  editNoun,
  HISTORY_FILTERS,
  type HistoryFilter,
  historyKindText,
  historySourceText,
  incomeMismatch,
  totalFees,
  tradeTotal,
} from "@/lib/asset-history";
import { formatDate, formatMoney, formatPrice, formatQuantity } from "@/lib/format";

const ACTION =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center rounded-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2";
const CELL = "px-3 py-2 align-top";
const NUM = `${CELL} text-right tabular-nums whitespace-nowrap`;
const NO_COMMENTS: ReadonlyMap<string, string> = new Map();
type Filter = HistoryFilter | "flagged";
/** Linhas à vista antes de "Mostrar as anteriores". */
const RECENT = 12;
const rowId = (id: string) => `linha-${id}`;
const CHIP =
  "focus-visible:outline-brand min-h-9 rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";

/**
 * Histórico do ativo: tudo o que a carteira considera dele, do mais antigo ao mais novo,
 * com a posição e o preço médio depois de cada passo; nos proventos, a quantidade paga ao
 * lado da que a carteira tinha. A linha apontada pela central vem destacada.
 *
 * Começa pelas linhas mais recentes; as anteriores aparecem com um toque.
 *
 * Os botões de cima filtram por tipo (compras, vendas, subscrições...). Em cada compra ou
 * venda aparecem os custos e o total com eles; na que veio de nota de corretagem, a nota
 * e com quantas operações os custos dela foram divididos (rateio pelo valor).
 *
 * Toda linha tem "Editar" (compra, venda, provento com a data com, desdobro, bonificação,
 * subscrição): quem usa abre o formulário do tipo, sem sair da tela.
 *
 * `comments` (tela do ativo): as linhas apontadas pela central vêm destacadas, com o
 * comentário do aviso, e ganham o filtro "Para conferir". `focus` pula para uma delas
 * (muda a cada clique em "Ver no histórico").
 */
export function AssetHistoryTable({
  ticker,
  comments = NO_COMMENTS,
  focus = null,
  hidden,
  onEdit,
}: {
  ticker: string;
  comments?: ReadonlyMap<string, string>;
  focus?: { id: string; seq: number } | null;
  hidden: boolean;
  onEdit: (row: AssetHistoryRow) => void;
}) {
  const load = useCallback(() => api.getAssetHistory(ticker), [ticker]);
  const history = useResource(load);
  const [filter, setFilter] = useState<Filter>("all");
  const [everything, setEverything] = useState(false);
  const ready = history.state.kind === "ready";

  // "Ver no histórico": mostra tudo o que está para conferir e rola até a linha.
  useEffect(() => {
    if (!focus || !ready) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- o clique vem de fora da tabela (pedido explícito da pessoa)
    setFilter("flagged");
    requestAnimationFrame(() =>
      document.getElementById(rowId(focus.id))?.scrollIntoView({ block: "center" }),
    );
  }, [focus, ready]);

  if (history.state.kind === "loading") {
    return <Pulse label="Carregando o histórico…" className="bg-mist h-40 rounded-xl" />;
  }
  if (history.state.kind === "error") {
    return <LoadError message={history.state.message} onRetry={history.reload} />;
  }
  const all = history.state.data;
  const counts = countHistory(all);
  const flaggedCount = all.filter((row) => comments.has(row.id)).length;
  // Depois de corrigir ou excluir, o filtro escolhido pode ficar sem linhas (e sem botão):
  // volta para "Todos" em vez de mostrar uma tabela vazia sem nada marcado.
  const current: Filter =
    filter === "flagged"
      ? flaggedCount > 0
        ? filter
        : "all"
      : filter !== "all" && counts[filter] === 0
        ? "all"
        : filter;
  const rows =
    current === "flagged" ? all.filter((row) => comments.has(row.id)) : filterHistory(all, current);
  const fees = totalFees(rows);
  // Do mais antigo ao mais novo: sem pedir tudo, ficam as linhas mais recentes (no fim).
  const older = everything || current === "flagged" ? 0 : Math.max(0, rows.length - RECENT);
  const currency = all[0]?.currency ?? "BRL";
  const money = (value: string | null, row: AssetHistoryRow) =>
    value === null ? "—" : formatMoney(value, row.currency, hidden);
  const price = (value: string | null, row: AssetHistoryRow) =>
    value === null ? "—" : hidden ? "••••" : formatPrice(value, row.currency);

  return (
    <div className="flex min-w-0 flex-col gap-3">
      {all.length > 0 && (
        <div className="flex flex-col gap-2">
          <div role="group" aria-label="Mostrar no histórico" className="flex flex-wrap gap-1.5">
            {HISTORY_FILTERS.filter(
              (option) => option.value === "all" || counts[option.value] > 0,
            ).map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={current === option.value}
                onClick={() => setFilter(option.value)}
                className={`${CHIP} ${
                  current === option.value
                    ? "border-brand bg-mist font-semibold"
                    : "border-line hover:bg-mist"
                }`}
              >
                {option.label} ({counts[option.value]})
              </button>
            ))}
            {flaggedCount > 0 && (
              <button
                type="button"
                aria-pressed={current === "flagged"}
                onClick={() => setFilter("flagged")}
                className={`${CHIP} ${
                  current === "flagged"
                    ? "border-warn-ink bg-warn-bg text-warn-ink font-semibold"
                    : "border-warn-ink text-warn-ink hover:bg-warn-bg"
                }`}
              >
                ⚠ Para conferir ({flaggedCount})
              </button>
            )}
          </div>
          {fees !== "0.00" && (
            <p className="text-muted text-sm">
              Custos pagos {filter === "all" ? "no ativo" : "nas linhas mostradas"}:{" "}
              <span className="text-ink font-semibold tabular-nums">
                {formatMoney(fees, currency, hidden)}
              </span>{" "}
              (corretagem, emolumentos e taxas; entram no preço médio das compras).
            </p>
          )}
        </div>
      )}
      {older > 0 && (
        <button
          type="button"
          onClick={() => setEverything(true)}
          className={`${BTN_LINK} self-start`}
        >
          Mostrar {older === 1 ? "a linha anterior" : `as ${older} linhas anteriores`}
        </button>
      )}
      <div
        role="region"
        tabIndex={0}
        aria-label={`Histórico de ${ticker}`}
        className="border-line focus-visible:outline-brand relative overflow-x-auto rounded-xl border focus-visible:outline-2"
      >
        <table className="w-full min-w-[54rem] text-sm">
          <caption className="sr-only">
            Histórico de {ticker}, do mais antigo ao mais novo, com a posição depois de cada passo
          </caption>
          <thead className="bg-mist text-muted text-left text-xs">
            <tr>
              <th scope="col" className={CELL}>
                Data
              </th>
              <th scope="col" className={CELL}>
                O que
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Quantidade
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Preço
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Valor
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Custos
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Total
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Posição depois
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Preço médio
              </th>
              <th scope="col" className={CELL}>
                <span className="sr-only">Editar</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(older).map((row) => {
              const comment = comments.get(row.id);
              const wrong = comment !== undefined;
              const mismatch = incomeMismatch(row);
              return (
                <tr
                  key={`${row.kind}-${row.id}`}
                  id={rowId(row.id)}
                  className={`border-line scroll-mt-24 border-t ${wrong ? "bg-warn-bg text-warn-ink" : ""} ${
                    focus?.id === row.id ? "outline-warn-ink outline-2 -outline-offset-2" : ""
                  }`}
                >
                  <td className={`${CELL} whitespace-nowrap tabular-nums`}>
                    {formatDate(row.day)}
                  </td>
                  <td className={CELL}>
                    <p className="font-semibold">{historyKindText(row)}</p>
                    {comment && <p className="text-xs font-semibold">⚠ {comment}</p>}
                    <p className={wrong ? "text-xs" : "text-muted text-xs"}>
                      {historySourceText(row)}
                      {row.cost_pending && " · custo a informar"}
                    </p>
                    {row.result !== null && (
                      <p className="text-xs">
                        Resultado da venda{row.cost_pending && " (incompleto)"}:{" "}
                        {formatMoney(row.result, row.currency, hidden)}
                      </p>
                    )}
                    {row.note && (
                      <p className="text-xs">
                        Nota {row.note.number} de {formatDate(row.note.trade_date)}: custos de{" "}
                        {formatMoney(row.note.costs, row.currency, hidden)}
                        {row.note.operations > 1
                          ? ` rateados entre ${row.note.operations} operações pelo valor de cada uma`
                          : ", todos nesta operação"}
                      </p>
                    )}
                    {row.kind === "income" && row.held_on && !comment && (
                      <p className={`text-xs ${mismatch ? "font-semibold" : ""}`}>
                        {mismatch && "⚠ "}A carteira tinha {formatQuantity(row.held, hidden)} em{" "}
                        {formatDate(row.held_on)}
                      </p>
                    )}
                  </td>
                  <td className={NUM}>
                    {row.quantity === null ? "—" : formatQuantity(row.quantity, hidden)}
                  </td>
                  <td className={NUM}>{price(row.unit_price, row)}</td>
                  <td className={NUM}>{money(row.amount, row)}</td>
                  <td className={NUM}>{money(row.fees, row)}</td>
                  <td className={NUM}>{money(tradeTotal(row), row)}</td>
                  <td className={NUM}>
                    {row.kind === "income" ? "—" : formatQuantity(row.held, hidden)}
                  </td>
                  <td className={NUM}>{row.kind === "income" ? "—" : price(row.average, row)}</td>
                  <td className={CELL}>
                    <button
                      type="button"
                      onClick={() => onEdit(row)}
                      aria-label={`Editar ${editNoun(row)} de ${formatDate(row.day)}`}
                      className={ACTION}
                    >
                      Editar
                    </button>
                  </td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td colSpan={10} className={`${CELL} text-muted`}>
                  Nada deste tipo no histórico.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

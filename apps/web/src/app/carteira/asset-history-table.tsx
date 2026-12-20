"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetHistoryRow } from "@/lib/api";
import { fixLink, historyKindText, historySourceText, incomeMismatch } from "@/lib/asset-history";
import { formatDate, formatMoney, formatPrice, formatQuantity } from "@/lib/format";

const ACTION =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center rounded-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2";
const CELL = "px-3 py-2 align-top";
const NUM = `${CELL} text-right tabular-nums whitespace-nowrap`;

/**
 * Histórico do ativo: tudo o que a carteira considera dele, do mais antigo ao mais novo,
 * com a posição e o preço médio depois de cada passo; nos proventos, a quantidade paga ao
 * lado da que a carteira tinha. A linha apontada pela central vem destacada.
 */
export function AssetHistoryTable({
  ticker,
  flagged,
  hidden,
  onEditTrade,
}: {
  ticker: string;
  flagged: string[];
  hidden: boolean;
  onEditTrade: (id: string) => void;
}) {
  const load = useCallback(() => api.getAssetHistory(ticker), [ticker]);
  const history = useResource(load);
  const flaggedRow = useRef<HTMLTableRowElement>(null);
  const ready = history.state.kind === "ready";

  useEffect(() => {
    if (ready) flaggedRow.current?.scrollIntoView({ block: "center" });
  }, [ready]);

  if (history.state.kind === "loading") {
    return <Pulse label="Carregando o histórico…" className="bg-mist h-40 rounded-xl" />;
  }
  if (history.state.kind === "error") {
    return <LoadError message={history.state.message} onRetry={history.reload} />;
  }
  const rows = history.state.data;
  const money = (value: string | null, row: AssetHistoryRow) =>
    value === null ? "—" : formatMoney(value, row.currency, hidden);
  const price = (value: string | null, row: AssetHistoryRow) =>
    value === null ? "—" : hidden ? "••••" : formatPrice(value, row.currency);

  return (
    <div className="border-line relative overflow-x-auto rounded-xl border">
      <table className="w-full min-w-[46rem] text-sm">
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
              Posição depois
            </th>
            <th scope="col" className={`${CELL} text-right`}>
              Preço médio
            </th>
            <th scope="col" className={CELL}>
              <span className="sr-only">Corrigir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const wrong = flagged.includes(row.id);
            const mismatch = incomeMismatch(row);
            const link = fixLink(row);
            return (
              <tr
                key={`${row.kind}-${row.id}`}
                ref={wrong ? flaggedRow : undefined}
                className={`border-line border-t ${wrong ? "bg-warn-bg text-warn-ink" : ""}`}
              >
                <td className={`${CELL} whitespace-nowrap tabular-nums`}>{formatDate(row.day)}</td>
                <td className={CELL}>
                  <p className="font-semibold">
                    {historyKindText(row)}
                    {wrong && <span className="ml-2">← este parece errado</span>}
                  </p>
                  <p className={wrong ? "text-xs" : "text-muted text-xs"}>
                    {historySourceText(row)}
                    {row.cost_pending && " · custo a informar"}
                  </p>
                  {row.result !== null && (
                    <p className="text-xs">
                      Resultado da venda: {formatMoney(row.result, row.currency, hidden)}
                    </p>
                  )}
                  {row.kind === "income" && row.held_on && (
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
                <td className={NUM}>
                  {row.kind === "income" ? "—" : formatQuantity(row.held, hidden)}
                </td>
                <td className={NUM}>{row.kind === "income" ? "—" : price(row.average, row)}</td>
                <td className={CELL}>
                  {link === null ? (
                    <button type="button" onClick={() => onEditTrade(row.id)} className={ACTION}>
                      Corrigir
                    </button>
                  ) : (
                    <Link href={link} className={ACTION}>
                      Abrir
                    </Link>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

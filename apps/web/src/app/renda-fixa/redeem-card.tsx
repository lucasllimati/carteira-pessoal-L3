"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { MoneyInput } from "@/components/number-input";
import { usePortfolio } from "@/components/portfolio-provider";
import {
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD_BASE,
  LABEL,
  NOTICE,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatPercent } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

const SOURCE: Record<api.RedeemCandidate["source"], string> = {
  treasury: "pelo preço do Tesouro",
  curve: "pela taxa combinada",
  balance: "pelo último saldo informado",
};

/** De onde resgatar primeiro: da menor para a maior mordida de IR e IOF. */
export function RedeemCard({ holdings, hidden }: { holdings: api.Holding[]; hidden: boolean }) {
  const taxed = holdings.filter(
    (h) =>
      !h.closed &&
      h.currency === "BRL" &&
      (h.asset_class === "renda_fixa" || h.asset_class === "tesouro"),
  );
  if (taxed.length < 2) return null;
  const scope = taxed.map((h) => [h.id, h.tax_regime, h.entries, h.current_value]).join("|");
  return <Loaded key={scope} hidden={hidden} />;
}

function Loaded({ hidden }: { hidden: boolean }) {
  const { quotes } = usePortfolio();
  const [amount, setAmount] = useState<string>();
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(() => api.getRedeemOrder(quotes, amount), [quotes, amount]);
  const { state, reload } = useResource(load);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!text.trim()) {
      setError("");
      setAmount(undefined);
      return;
    }
    const value = parseDecimalInput(text, 2);
    if (value === null || Number(value) <= 0) {
      setError(`Informe quanto você precisa (${DECIMAL_HINT}).`);
      return;
    }
    setError("");
    setAmount(value);
  };

  return (
    <section aria-labelledby="resgatar" className={CARD}>
      <div>
        <h2 id="resgatar" className={CARD_TITLE}>
          De onde resgatar primeiro
        </h2>
        <p className={SUBTITLE}>
          Da menor para a maior mordida de imposto se o resgate fosse hoje. A reserva de emergência
          fica por último.
        </p>
      </div>
      <form onSubmit={submit} noValidate className="flex flex-wrap items-end gap-3">
        <label className={LABEL}>
          Quanto você precisa na conta (R$)
          <MoneyInput
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="5.000,00"
            className={`${FIELD_BASE} w-44`}
          />
        </label>
        <button type="submit" className={BTN_SECONDARY}>
          Ver de onde tirar
        </button>
      </form>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      {state.kind === "loading" && (
        <div role="status" className="bg-mist h-40 animate-pulse rounded-xl">
          <span className="sr-only">Calculando o imposto de cada um…</span>
        </div>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <RedeemList order={state.data} asked={amount !== undefined} hidden={hidden} />
      )}
    </section>
  );
}

export function RedeemList({
  order,
  asked,
  hidden,
}: {
  order: api.RedeemOrder;
  asked: boolean;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <>
      {asked && Number(order.missing) > 0 && (
        <p role="status" className={NOTICE}>
          Resgatando tudo ainda faltam {money(order.missing)}.
        </p>
      )}
      <ol className="divide-line divide-y">
        {order.items.map((item, index) => {
          const tax = Number(item.total.iof) + Number(item.total.income_tax) > 0;
          return (
            <li key={item.id} className="flex flex-col gap-1 py-3 text-sm">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <h3 className="font-semibold break-words">
                  {index + 1}. {item.name}
                  {item.is_emergency_reserve && (
                    <span className="text-muted font-normal"> · reserva de emergência</span>
                  )}
                </h3>
                <p className="tabular-nums">
                  {tax
                    ? `imposto de ${formatPercent(item.tax_pct).replace("+", "")} do valor`
                    : "sem imposto hoje"}
                </p>
              </div>
              {item.take && (
                <p className="font-medium tabular-nums">
                  Resgate {money(item.take.gross)} para receber {money(item.take.net)}
                </p>
              )}
              <p className="text-muted tabular-nums">
                Tudo: {money(item.total.gross)} ({SOURCE[item.source]}), líquido{" "}
                {money(item.total.net)}
                {item.maturity_date && ` · vence em ${formatDate(item.maturity_date)}`}
              </p>
              {item.next_drop && (
                <p className="text-muted">
                  Esperando até {formatDate(item.next_drop.day)}, o imposto cai{" "}
                  {money(item.next_drop.saving)}.
                </p>
              )}
            </li>
          );
        })}
      </ol>
      <LeftOut
        items={order.unknown.filter((u) => u.reason === "tax")}
        why="Fora da fila, sem a tributação informada"
        how="Abra cada um e toque em Editar para informar."
      />
      <LeftOut
        items={order.unknown.filter((u) => u.reason === "balance")}
        why="Fora da fila, sem o saldo de hoje"
        how="Sem ele não dá para saber o rendimento nem o imposto: atualize o saldo."
      />
      <p className="text-muted text-xs">
        Estimativa pelo caso rf-001 (Lei 11.033/2004 e Decreto 6.306/2007); o banco retém na fonte.
        O app não conhece carência, liquidez nem o deságio de vender antes do vencimento: confira no
        banco. Pagar menos imposto não quer dizer que é o pior investimento para manter.
      </p>
    </>
  );
}

function LeftOut({
  items,
  why,
  how,
}: {
  items: api.RedeemOrder["unknown"];
  why: string;
  how: string;
}) {
  if (items.length === 0) return null;
  return (
    <p className={NOTICE}>
      {why}: {items.map((item) => item.name).join(", ")}. {how}
    </p>
  );
}

"use client";

import { useState } from "react";

import { SignedMoney } from "@/components/finance";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { formatDate, formatMoney, formatQuantity, type CurrencyCode } from "@/lib/format";
import { count } from "@/lib/plural";

/** "E se eu não tivesse vendido?" (ideia A5): só busca quando a pessoa pede. */
export function UnsoldCard({ hidden }: { hidden: boolean }) {
  const [report, setReport] = useState<api.UnsoldReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function compare() {
    setBusy(true);
    setMessage(null);
    try {
      setReport(await api.getUnsold());
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="nao-vendido" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="nao-vendido" className={CARD_TITLE}>
            E se eu não tivesse vendido?
          </h2>
          <p className={SUBTITLE}>
            Cada venda contra o valor de hoje das mesmas ações, com os proventos que elas pagaram
            depois.
          </p>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() => void compare()}
          className={BTN_SECONDARY}
        >
          {busy ? "Buscando…" : report ? "Atualizar" : "Comparar"}
        </button>
      </div>
      {!report && (
        <p className="text-muted text-xs">
          Só os códigos dos ativos são enviados ao Yahoo Finance.
        </p>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      <div aria-live="polite">{report && <UnsoldResult report={report} hidden={hidden} />}</div>
    </section>
  );
}

export function UnsoldResult({ report, hidden }: { report: api.UnsoldReport; hidden: boolean }) {
  const currencies = [...new Set(report.items.map((item) => item.currency))];
  return (
    <div className="flex flex-col gap-5">
      {currencies.map((currency) => (
        <UnsoldList
          key={currency}
          items={report.items.filter((item) => item.currency === currency)}
          currency={currency}
          hidden={hidden}
        />
      ))}
      {report.items.length === 0 && report.missing.length === 0 && (
        <p className="text-sm">Nenhuma venda para comparar (day trade não entra).</p>
      )}
      {report.missing.length > 0 && (
        <p className="text-muted text-sm">
          Sem dados públicos agora: {report.missing.join(", ")}. O código pode ter mudado ou saído
          da bolsa.
        </p>
      )}
      {report.left_out > 0 && (
        <p className="text-muted text-sm">
          Só as vendas mais recentes:{" "}
          {count(report.left_out, "mais antiga ficou", "mais antigas ficaram")} de fora.
        </p>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">Como é calculado</summary>
        <p className="text-muted mt-2 max-w-prose">
          As ações vendidas, já com desdobramentos e bonificações, pela cotação de agora, mais os
          proventos com data depois da venda, menos o que você recebeu ao vender. Não desconta
          imposto e não sabe o que você fez com o dinheiro: se ele rendeu em outro lugar, a
          diferença é menor.
        </p>
      </details>
    </div>
  );
}

function UnsoldList({
  items,
  currency,
  hidden,
}: {
  items: api.UnsoldSale[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const total = sumMoney(items.map((item) => item.difference));
  const verdict = total.startsWith("-")
    ? "Somando tudo, vender foi melhor"
    : "Somando tudo, ficar teria rendido mais";
  return (
    <div className="flex flex-col gap-2">
      <p className="flex flex-wrap items-baseline justify-between gap-x-4">
        <span className="font-medium">{hidden ? "Diferença somada" : verdict}</span>
        <Difference value={total} currency={currency} hidden={hidden} />
      </p>
      <ul className="divide-line divide-y text-sm">
        {items.map((item, index) => (
          <li
            key={`${item.trade_date}-${item.ticker}-${index}`}
            className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2.5"
          >
            <div>
              <p className="font-semibold">
                {item.ticker}{" "}
                <span className="text-muted font-normal">
                  · vendido em {formatDate(item.trade_date)} por {money(item.proceeds)}
                </span>
              </p>
              <p className="text-muted">
                Hoje valeria {money(item.value_now)}
                {item.quantity_now !== item.quantity &&
                  ` (${formatQuantity(item.quantity_now, hidden)} ações depois de desdobramentos)`}
                {item.income !== "0.00" && `, mais ${money(item.income)} de proventos`}
              </p>
            </div>
            <Difference value={item.difference} currency={currency} hidden={hidden} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function Difference({
  value,
  currency,
  hidden,
}: {
  value: string;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  return (
    <SignedMoney
      amount={value}
      currency={currency}
      hidden={hidden}
      gainLabel="a mais se tivesse ficado"
      lossLabel="a menos se tivesse ficado"
    />
  );
}

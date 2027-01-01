"use client";

import { useState } from "react";

import { IndexChart } from "@/components/charts/index-chart";
import { StatRow } from "@/components/charts/stat-row";
import { useConfirm } from "@/components/confirm-dialog";
import {
  BTN_LINK,
  BTN_PRIMARY,
  CARD,
  CARD_TITLE,
  ROW_LINK,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatMonth, formatMonthLong, toChartNumber } from "@/lib/format";
import { basketChange, itemChange, pctText } from "@/lib/price-inflation";

import { PriceForm } from "./price-form";

/** A cesta fixa da pessoa: os mesmos produtos, sempre, pelo preço que ela anota. */
export function BasketCard({
  data,
  hidden,
  reload,
}: {
  data: api.Basket;
  hidden: boolean;
  reload: () => Promise<void>;
}) {
  const ask = useConfirm();
  /** O produto do formulário aberto; vazio = produto novo. */
  const [writing, setWriting] = useState<string | null>(null);
  const [error, setError] = useState("");
  const { items, points } = data;
  const change = basketChange(points);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const remove = async (name: string, price: api.BasketPrice) => {
    const sure = await ask(`${name}, ${formatDate(price.on_date)}: ${money(price.price)}.`, {
      title: "Excluir este preço?",
      confirmLabel: "Excluir",
    });
    if (!sure) return;
    try {
      setError("");
      await api.deleteBasketPrice(price.id);
      await reload();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não deu certo.");
    }
  };

  return (
    <section aria-labelledby="cesta" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <h2 id="cesta" className={CARD_TITLE}>
            Sua cesta
          </h2>
          <p className={SUBTITLE}>
            Escolha de 10 a 20 coisas que você sempre compra, da mesma marca e tamanho, e anote o
            preço uma vez por mês. Como a cesta não muda, a diferença é só preço.
          </p>
        </div>
        {writing === null && items.length > 0 && (
          <button type="button" onClick={() => setWriting("")} className={BTN_LINK}>
            Novo produto
          </button>
        )}
      </div>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      {writing === null && items.length === 0 && (
        <button
          type="button"
          onClick={() => setWriting("")}
          className={`${BTN_PRIMARY} self-start`}
        >
          Anotar o primeiro produto
        </button>
      )}
      {writing !== null && (
        <PriceForm
          key={writing}
          item={items.find((item) => item.name === writing)}
          onCancel={() => setWriting(null)}
          onSaved={async () => {
            setWriting(null);
            await reload();
          }}
        />
      )}
      {points.length > 1 && (
        <>
          <StatRow
            stats={[
              {
                label: `Desde ${formatMonthLong(points[0].month)}`,
                value: pctText(change.total),
              },
              ...(change.year === null
                ? []
                : [{ label: "Em 12 meses", value: pctText(change.year) }]),
              { label: "A cesta do mês custa", value: money(points[points.length - 1].cost) },
            ]}
          />
          <IndexChart
            dates={points.map((point) => `${point.month}-01`)}
            labels={points.map((point) => formatMonth(point.month))}
            titles={points.map((point) => formatMonthLong(point.month))}
            series={[
              {
                key: "basket",
                name: "Sua cesta",
                color: "var(--series-1)",
                main: true,
                values: points.map((point) => toChartNumber(point.index)),
                texts: points.map((point) => pctText(toChartNumber(point.index) - 100)),
              },
            ]}
            ariaLabel="Quanto o preço da sua cesta mudou desde o começo"
            heightClass="h-52"
          />
        </>
      )}
      {items.length > 0 && (
        <ul className="divide-line divide-y text-sm">
          {items.map((item) => {
            const last = item.prices[item.prices.length - 1];
            const moved = itemChange(item);
            return (
              <li key={item.name} className="flex flex-col gap-1 py-2.5">
                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                  <span className="min-w-0 break-words">
                    <span className="font-semibold">{item.name}</span>{" "}
                    <span className="text-muted">
                      {item.quantity.replace(".", ",")} por mês · {formatDate(last.on_date)}
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-x-4 tabular-nums">
                    {moved !== null && <span className="text-muted">{pctText(moved)}</span>}
                    <span className="font-semibold">{money(last.price)}</span>
                    <button
                      type="button"
                      onClick={() => setWriting(item.name)}
                      aria-label={`Anotar preço de ${item.name}`}
                      className={ROW_LINK}
                    >
                      Anotar preço
                    </button>
                  </span>
                </div>
                <details>
                  <summary className="text-muted cursor-pointer text-xs">
                    Preços anotados ({item.prices.length})
                  </summary>
                  <ul>
                    {item.prices.toReversed().map((price) => (
                      <li key={price.id} className="flex items-center justify-between gap-4">
                        <span className="tabular-nums">
                          {formatDate(price.on_date)} · {money(price.price)}
                        </span>
                        <button
                          type="button"
                          onClick={() => void remove(item.name, price)}
                          aria-label={`Excluir o preço de ${item.name} em ${formatDate(price.on_date)}`}
                          className={ROW_QUIET}
                        >
                          Excluir
                        </button>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

"use client";

import { useCallback } from "react";

import { BTN_SECONDARY, CARD, CARD_TITLE, ROW_ACTION, ROW_QUIET, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney } from "@/lib/format";
import { whenFree } from "@/lib/when-free";

import type { Run } from "./run";

/** "Para resolver": o IOF que veio separado da compra no exterior; some quando não há. */
export function ForeignTaxCard({
  month,
  hidden,
  busy,
  run,
}: {
  month: string;
  hidden: boolean;
  busy: boolean;
  run: Run;
}) {
  const load = useCallback(() => whenFree(() => api.listForeignTaxes(month)), [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") return null;
  if (state.kind === "error") {
    return (
      <section aria-label="IOF das compras no exterior" className={CARD}>
        <p className="text-muted text-sm">Não deu para procurar o IOF das compras agora.</p>
        <button
          type="button"
          onClick={() => void reload()}
          className={`${BTN_SECONDARY} self-start`}
        >
          Tentar de novo
        </button>
      </section>
    );
  }
  return (
    <ForeignTaxes
      items={state.data}
      hidden={hidden}
      busy={busy}
      onAnswer={(item, together) =>
        void run(async () => {
          await api.answerForeignTax(month, item.tax.id, together);
          await reload();
        })
      }
    />
  );
}

export function ForeignTaxes({
  items,
  hidden,
  busy,
  onAnswer,
}: {
  items: api.PurchaseTax[];
  hidden: boolean;
  busy: boolean;
  onAnswer: (item: api.PurchaseTax, together: boolean) => void;
}) {
  if (items.length === 0) return null;
  return (
    <section aria-labelledby="iof-compras" className={CARD}>
      <div>
        <h2 id="iof-compras" className={CARD_TITLE}>
          IOF de compra no exterior
        </h2>
        <p className={SUBTITLE}>
          O IOF recebe a categoria e o nome da compra que o causou. Os dois continuam na lista.
        </p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {items.map((item) => {
          const { tax, purchase } = item;
          const name = entryOf(purchase).name;
          const money = (value: string) =>
            formatMoney(value.replace("-", ""), purchase.currency, hidden);
          return (
            <li key={tax.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
              <span className="min-w-0 flex-1 basis-56 break-words">
                <span className="block font-medium">{name}</span>
                <span className="text-muted block">
                  {formatDate(purchase.posted_on)} · {money(purchase.amount)} mais{" "}
                  {money(tax.amount)} de IOF
                </span>
                <span className="block">
                  Custou {money(sumMoney([purchase.amount, tax.amount]))} no total
                </span>
              </span>
              <span className="flex flex-wrap">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onAnswer(item, true)}
                  className={ROW_ACTION}
                >
                  Pôr junto<span className="sr-only">: IOF de {name}</span>
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onAnswer(item, false)}
                  className={ROW_QUIET}
                >
                  Não é desta<span className="sr-only">: IOF de {name}</span>
                </button>
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

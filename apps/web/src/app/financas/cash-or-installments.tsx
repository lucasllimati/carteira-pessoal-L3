"use client";

import { useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { FIELD, LABEL } from "@/components/ui";
import { formatMoney } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { compareInstallments } from "@/lib/installments";

/** "À vista ou parcelado?": qual sai mais barato com o dinheiro rendendo. Só simula. */
export function CashOrInstallments() {
  const [values, setValues] = useState({ cash: "", each: "", count: "10", pct: "0,80" });
  const [firstNow, setFirstNow] = useState(false);
  const set = (patch: Partial<typeof values>) => setValues((old) => ({ ...old, ...patch }));
  const [cash, each, pct] = [
    parseDecimalInput(values.cash, 2),
    parseDecimalInput(values.each, 2),
    parseDecimalInput(values.pct, 2),
  ];
  const result =
    cash && each && pct !== null
      ? compareInstallments({
          cash,
          each,
          count: Number(values.count),
          monthlyPct: pct,
          firstNow,
        })
      : null;
  const money = (value: string) => formatMoney(value, "BRL");

  return (
    <details className="bg-surface rounded-2xl p-5 sm:p-6">
      <summary className="font-display cursor-pointer text-lg font-semibold">
        À vista ou parcelado?
      </summary>
      <div className="mt-4 flex flex-col gap-4 text-sm">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={LABEL}>
            Preço à vista (R$)
            <MoneyInput
              value={values.cash}
              onChange={(e) => set({ cash: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Quantas parcelas
            <input
              inputMode="numeric"
              value={values.count}
              onChange={(e) => set({ count: e.target.value.replace(/\D/g, "").slice(0, 3) })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Valor de cada parcela (R$)
            <MoneyInput
              value={values.each}
              onChange={(e) => set({ each: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Seu dinheiro rende por mês (%)
            <PercentInput
              value={values.pct}
              onChange={(e) => set({ pct: e.target.value })}
              className={FIELD}
            />
          </label>
        </div>
        <label className="flex min-h-9 items-center gap-2">
          <input
            type="checkbox"
            checked={firstNow}
            onChange={(e) => setFirstNow(e.target.checked)}
            className="size-4"
          />
          A primeira parcela é paga na hora da compra
        </label>
        <div role="status" className="bg-mist rounded-xl p-4">
          {result === null ? (
            "Preencha os valores para comparar (até 120 parcelas)."
          ) : (
            <>
              <p className="font-semibold">
                {result.better === "same"
                  ? "Dá no mesmo."
                  : result.better === "cash"
                    ? `À vista sai ${money(result.difference.replace("-", ""))} mais barato.`
                    : `Parcelado sai ${money(result.difference)} mais barato, se o dinheiro ficar mesmo guardado.`}
              </p>
              <p className="mt-1">
                As parcelas somam {money(result.total)}. Com o dinheiro rendendo até cada uma, elas
                custam {money(result.presentCost)} hoje.
                {result.hiddenPct &&
                  ` Quem parcela paga juros de ${result.hiddenPct.replace(".", ",")}% ao mês, mesmo que a loja diga “sem juros”.`}
              </p>
            </>
          )}
        </div>
        <p className="text-muted text-xs">
          O rendimento é só um exemplo: troque pelo que a sua aplicação rende por mês, já sem o
          imposto. Parcelar também ocupa o limite do cartão.
        </p>
      </div>
    </details>
  );
}

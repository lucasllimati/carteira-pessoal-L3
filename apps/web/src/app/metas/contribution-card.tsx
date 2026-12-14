"use client";

import Link from "next/link";
import { useState } from "react";

import { StatRow } from "@/components/charts/stat-row";
import { BTN_LINK } from "@/components/ui";
import { FIELD, LABEL } from "@/components/trade-form";
import type { MagicAsset, MagicBasisKey } from "@/lib/api";
import { buyHref } from "@/lib/buy-link";
import type { ContributionItem, ContributionTarget } from "@/lib/contribution";
import { planContribution } from "@/lib/contribution";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPerUnit, formatQuantity } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";

const TARGET_LABEL: Record<ContributionTarget, string> = {
  goal: "Minhas metas",
  magic: "Número mágico",
};

/** "Tenho R$ X para aportar: o que comprar para avançar mais?" Nada é gravado. */
export function ContributionCard({
  assets,
  basis,
  currency,
  hidden,
}: {
  assets: MagicAsset[];
  basis: MagicBasisKey;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const hasOpenGoal = assets.some((a) => a.goal !== null && !a.goal.done);
  const [chosen, setChosen] = useState<ContributionTarget | null>(null);
  const [text, setText] = useState("");
  const target = chosen ?? (hasOpenGoal ? "goal" : "magic");
  const amount = text.trim() === "" ? null : parseDecimalInput(text, 2);
  const plan = planContribution(assets, { target, basis, amount: amount ?? "0" });
  const money = (value: string) => formatMoney(value, currency, hidden);
  const per = basis === "last_payment" ? "por pagamento" : "por mês";

  return (
    <section
      aria-labelledby="aporte"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="aporte" className="font-display text-lg font-semibold">
          Tenho um valor para aportar
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Veja o que comprar para fechar o maior número de objetivos: primeiro o que sai mais barato
          completar, depois o que couber dos próximos. Nada é gravado.
        </p>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <label className={`${LABEL} w-48`}>
          Valor do aporte ({currency === "BRL" ? "R$" : "US$"})
          <input
            inputMode="decimal"
            value={text}
            placeholder="1.000,00"
            onChange={(event) => setText(event.target.value)}
            aria-invalid={text.trim() !== "" && amount === null}
            className={FIELD}
          />
        </label>
        <fieldset className="flex flex-wrap gap-4 pb-2.5 text-sm">
          <legend className="sr-only">Objetivo</legend>
          {(Object.keys(TARGET_LABEL) as ContributionTarget[]).map((option) => (
            <label key={option} className="flex items-center gap-2">
              <input
                type="radio"
                name="objetivo"
                checked={target === option}
                onChange={() => setChosen(option)}
                className="accent-brand size-4"
              />
              {TARGET_LABEL[option]}
            </label>
          ))}
        </fieldset>
      </div>

      <div aria-live="polite" className="flex flex-col gap-4">
        {text.trim() !== "" && amount === null ? (
          <p className="text-loss text-sm">Valor inválido: {DECIMAL_HINT}.</p>
        ) : plan.targets === 0 ? (
          <p className="text-muted text-sm">
            {target === "goal"
              ? "Nenhuma meta em aberto com preço nesta moeda. Defina uma meta na lista abaixo."
              : "Nenhum ativo abaixo do número mágico nesta base."}
          </p>
        ) : amount === null ? (
          <p className="text-muted text-sm">
            {plan.targets} {plan.targets === 1 ? "objetivo em aberto" : "objetivos em aberto"}.
            Informe o valor.
          </p>
        ) : plan.items.length === 0 ? (
          <p className="text-muted text-sm">
            O valor não chega a uma unidade de nenhum ativo com objetivo em aberto.
          </p>
        ) : (
          <>
            <StatRow
              stats={[
                { label: "Usado", value: money(plan.spent) },
                { label: "Sobra", value: money(plan.leftover) },
                { label: "Objetivos fechados", value: `${plan.completed} de ${plan.targets}` },
                { label: "Rendimento a mais", value: money(plan.extraIncome), note: per },
              ]}
            />
            <ul className="divide-line divide-y">
              {plan.items.map((item) => (
                <ContributionLine
                  key={item.ticker}
                  item={item}
                  target={target}
                  currency={currency}
                  hidden={hidden}
                />
              ))}
            </ul>
          </>
        )}
      </div>
      <p className="text-muted text-xs">
        Conta feita com os seus critérios e o preço mostrado, sem taxas. Não é recomendação de
        investimento.
      </p>
    </section>
  );
}

export function ContributionLine({
  item,
  target,
  currency,
  hidden,
}: {
  item: ContributionItem;
  target: ContributionTarget;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const done = target === "goal" ? "completa a etapa da meta" : "chega ao número mágico";
  return (
    <li className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3">
      <p>
        <span className="font-semibold">{item.ticker}</span>{" "}
        <span className="tabular-nums">
          comprar {formatQuantity(item.units, hidden)} ×{" "}
          {formatPerUnit(item.price, currency, hidden)}
        </span>
      </p>
      <p className="flex items-baseline gap-3">
        <span className="font-semibold tabular-nums">
          {formatMoney(item.cost, currency, hidden)}
        </span>
        <Link
          href={buyHref({ ticker: item.ticker, quantity: item.units, price: item.price, currency })}
          className={BTN_LINK}
          aria-label={`Lançar a compra de ${item.ticker}`}
        >
          Lançar
        </Link>
      </p>
      <p className="text-muted basis-full text-sm">
        {item.completes ? (
          <span className="text-gain font-semibold">✓ {done}</span>
        ) : (
          `ficam faltando ${formatQuantity(item.remainingUnits, hidden)}`
        )}
        {item.priceSource === "average_cost" && " · pelo seu preço médio"}
      </p>
    </li>
  );
}

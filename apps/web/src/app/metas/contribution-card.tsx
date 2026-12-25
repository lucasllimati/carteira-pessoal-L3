"use client";

import Link from "next/link";
import { useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { StatRow } from "@/components/charts/stat-row";
import { BTN_LINK, CARD } from "@/components/ui";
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
  next: "Próximo nível",
  magic: "Nível do número mágico",
};
const MAX_LEVEL = 1000;

/** Nível-alvo digitado: inteiro de 1 a 1.000, senão `null`. */
export function parseLevel(text: string): number | null {
  const level = /^\d{1,4}$/.test(text.trim()) ? Number(text.trim()) : NaN;
  return level >= 1 && level <= MAX_LEVEL ? level : null;
}

/** O que a linha diz quando a compra fecha o objetivo. */
export function doneText(target: ContributionTarget, level: number): string {
  if (target === "goal") return "completa a etapa da meta";
  if (target === "next") return "chega ao próximo nível";
  return level === 1 ? "chega ao número mágico" : `chega ao nível ${level}`;
}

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
  const [levelText, setLevelText] = useState("1");
  const target = chosen ?? (hasOpenGoal ? "goal" : "magic");
  const amount = text.trim() === "" ? null : parseDecimalInput(text, 2);
  const parsedLevel = parseLevel(levelText);
  const level = parsedLevel ?? 1;
  const badLevel = target === "magic" && parsedLevel === null;
  const plan = planContribution(assets, {
    target,
    basis,
    amount: amount ?? "0",
    ...(target === "magic" ? { level } : {}),
  });
  const money = (value: string) => formatMoney(value, currency, hidden);
  const per = basis === "last_payment" ? "por pagamento" : "por mês";

  return (
    <section aria-labelledby="aporte" className={CARD}>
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
          <MoneyInput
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
        {target === "magic" && (
          <label className={`${LABEL} w-32`}>
            Nível
            <input
              inputMode="numeric"
              value={levelText}
              onChange={(event) => setLevelText(event.target.value)}
              aria-invalid={badLevel}
              aria-describedby="nivel-ajuda"
              className={FIELD}
            />
          </label>
        )}
      </div>
      {target === "magic" && (
        <p id="nivel-ajuda" className="text-muted -mt-2 text-xs">
          Nível N: o rendimento médio compra N cotas por período (nível 1 é o número mágico).
        </p>
      )}

      <div aria-live="polite" className="flex flex-col gap-4">
        {text.trim() !== "" && amount === null ? (
          <p className="text-loss text-sm">Valor inválido: {DECIMAL_HINT}.</p>
        ) : badLevel ? (
          <p className="text-loss text-sm">Nível inválido: use um número inteiro de 1 a 1.000.</p>
        ) : plan.targets === 0 ? (
          <p className="text-muted text-sm">
            {target === "goal"
              ? "Nenhuma meta em aberto com preço nesta moeda. Defina uma meta na lista abaixo."
              : target === "next"
                ? "Nenhum ativo com próximo nível nesta base."
                : level === 1
                  ? "Nenhum ativo abaixo do número mágico nesta base."
                  : `Nenhum ativo abaixo do nível ${level} nesta base.`}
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
                  level={level}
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
  level = 1,
  currency,
  hidden,
}: {
  item: ContributionItem;
  target: ContributionTarget;
  level?: number;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const done = doneText(target, level);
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

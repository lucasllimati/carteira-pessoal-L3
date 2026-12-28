"use client";

import Link from "next/link";
import { useCallback } from "react";

import * as api from "@/lib/api";
import { classKey, classNameOf } from "@/lib/class-key";
import { toCents } from "@/lib/decimal";
import { formatMoney, formatShare } from "@/lib/format";

import { Pulse } from "./card";
import { PlanTickers } from "./class-allocation";
import { BTN_LINK } from "./ui";
import { useScopedResource } from "./use-scoped-resource";

/** Um valor em reais dividido entre as classes abaixo da meta: a conta de "Quanto vou aportar". */
export function ClassPlan({
  amount,
  hidden,
  quotes,
}: {
  amount: string;
  hidden: boolean;
  quotes: boolean;
}) {
  const load = useCallback(() => api.planContribution("BRL", amount, quotes), [amount, quotes]);
  const { state } = useScopedResource(load, `${amount}|${quotes}`);
  if (state.kind === "loading") return <Pulse label="Dividindo o valor…" className="h-24" />;
  if (state.kind === "error") return <p className="text-muted text-sm">{state.message}</p>;
  return <ClassPlanList items={state.data.items} hidden={hidden} quotes={quotes} />;
}

export function ClassPlanList({
  items,
  hidden,
  quotes,
}: {
  items: api.PlanItem[];
  hidden: boolean;
  quotes: boolean;
}) {
  const shown = items.filter((item) => toCents(item.amount) > BigInt(0));
  if (shown.length === 0)
    return (
      <p className="text-muted text-sm">
        Defina a meta de cada classe para ver a divisão.{" "}
        <Link href="/carteira" className={BTN_LINK}>
          Definir as metas
        </Link>
      </p>
    );
  return (
    <ul className="divide-line divide-y text-sm" aria-label="Classes abaixo da meta">
      {shown.map((item) => (
        <li key={classKey(item)} className="flex flex-col gap-2 py-2.5">
          <span className="flex items-baseline justify-between gap-3">
            <span>
              <span className="font-semibold">{classNameOf(item)}</span>
              <span className="text-muted block tabular-nums">
                fica com {formatShare(item.after_pct, hidden)} (meta{" "}
                {formatShare(item.target_pct, hidden)})
              </span>
            </span>
            <span className="font-semibold whitespace-nowrap tabular-nums">
              {formatMoney(item.amount, "BRL", hidden)}
            </span>
          </span>
          <PlanTickers item={item} currency="BRL" hidden={hidden} quotes={quotes} />
        </li>
      ))}
    </ul>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";

import { Skeleton } from "@/components/card";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  backupCheck,
  banksCheck,
  type Freshness,
  holdingsCheck,
  investmentsCheck,
  ordered,
  quotesCheck,
  statementCheck,
} from "@/lib/freshness";
import { count } from "@/lib/plural";

/** Cada fonte por si: uma que falhe não esconde as outras. */
async function load() {
  const [banks, accounts, statements, imports, holdings, backup] = await Promise.allSettled([
    api.getBanks(),
    api.listFinanceAccounts(),
    api.listFinanceImports(),
    api.listImports(),
    api.listHoldings(),
    api.getBackupStatus(),
  ]);
  const value = <T,>(result: PromiseSettledResult<T>) =>
    result.status === "fulfilled" ? result.value : null;
  return {
    banks: value(banks),
    accounts: value(accounts),
    statements: value(statements),
    imports: value(imports),
    holdings: value(holdings),
    backup: value(backup),
  };
}

/** Todas as fontes num lugar só: quando cada uma foi lida e o que resolver. */
export function FreshnessView() {
  const { state } = useResource(load);
  const { data, quotes, status } = usePortfolio();
  const [now] = useState(() => new Date());
  if (state.kind !== "ready" || (!data && status.kind === "loading"))
    return <Skeleton label="Conferindo cada fonte…" className="h-[32rem]" />;
  const read = state.data;
  const items = ordered(
    [
      read.banks && banksCheck(read.banks.links, now),
      read.banks &&
        read.accounts &&
        read.statements &&
        statementCheck(read.accounts, read.banks.links, read.statements, now),
      data && quotesCheck(data.positions, quotes, now),
      read.imports && investmentsCheck(read.imports, now),
      read.holdings && holdingsCheck(read.holdings, now),
      read.backup && backupCheck(read.backup, now),
    ].filter((item) => item !== null),
  );
  return <FreshnessList items={items} missing={6 - items.length} />;
}

export function FreshnessList({ items, missing }: { items: Freshness[]; missing: number }) {
  const late = items.filter((item) => item.ok === false).length;
  return (
    <section aria-labelledby="em-dia" className={CARD}>
      <div>
        <h1 className="sr-only">Tudo em dia?</h1>
        <h2 id="em-dia" className={CARD_TITLE}>
          {late > 0
            ? `${count(late, "ponto")} para resolver`
            : missing > 0
              ? "Tudo certo no que deu para conferir"
              : "Tudo em dia"}
        </h2>
        <p className={SUBTITLE}>De onde vêm os números do app e quando cada fonte foi lida.</p>
      </div>
      <ul className="divide-line divide-y">
        {items.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <Mark ok={item.ok} />
            <span className="min-w-0 flex-1 basis-56">
              <span className="font-medium">{item.label}</span>
              <span className="text-muted block break-words">{item.detail}</span>
            </span>
            {item.action && (
              <Link href={item.action.href} className={BTN_SECONDARY}>
                {item.action.label}
              </Link>
            )}
          </li>
        ))}
      </ul>
      {missing > 0 && (
        <p role="status" className="text-warn-ink text-sm">
          {count(missing, "fonte não respondeu", "fontes não responderam")}. Abra a tela de novo em
          alguns minutos.
        </p>
      )}
    </section>
  );
}

function Mark({ ok }: { ok: boolean | null }) {
  const [text, tone] =
    ok === null
      ? ["Sem uso", "bg-mist text-muted"]
      : ok
        ? ["Certo", "bg-mist text-gain"]
        : ["Resolver", "bg-warn-bg text-warn-ink"];
  return (
    <span
      className={`w-20 shrink-0 rounded-full px-2 py-0.5 text-center text-xs font-semibold ${tone}`}
    >
      {text}
    </span>
  );
}

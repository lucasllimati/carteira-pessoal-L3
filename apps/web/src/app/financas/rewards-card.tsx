"use client";

import { useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_SECONDARY, CARD, CARD_TITLE, ROW_ACTION, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { expiry, KIND_LABEL, rewardAmount, yearResult } from "@/lib/rewards";

import { RewardForm } from "./reward-form";

/** Cashback, pontos e milhas (ideia B7): saldo, o que vence e se o cartão paga a anuidade. */
export function RewardsCard({ hidden }: { hidden: boolean }) {
  const rewards = useResource(api.listRewards);
  const [editing, setEditing] = useState<string | null>(null);
  const saved = async () => {
    setEditing(null);
    await rewards.reload();
  };
  const list = rewards.state.kind === "ready" ? rewards.state.data : [];
  return (
    <section aria-labelledby="programas" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="programas" className={CARD_TITLE}>
            Cashback, pontos e milhas
          </h2>
          <p className={SUBTITLE}>
            {list.length === 0
              ? "Anote o saldo de cada programa e quando vence, e veja se o cartão paga a anuidade."
              : "O que vence primeiro fica em cima. O saldo é o que você anotou."}
          </p>
        </div>
        {editing !== "new" && !hidden && rewards.state.kind === "ready" && (
          <button type="button" onClick={() => setEditing("new")} className={BTN_SECONDARY}>
            Adicionar programa
          </button>
        )}
      </div>
      {rewards.state.kind === "loading" && (
        <div role="status" className="bg-mist h-12 animate-pulse rounded-xl">
          <span className="sr-only">Carregando os programas…</span>
        </div>
      )}
      {rewards.state.kind === "error" && (
        <LoadError message={rewards.state.message} onRetry={rewards.reload} />
      )}
      {editing === "new" && !hidden && (
        <RewardForm onSaved={saved} onCancel={() => setEditing(null)} />
      )}
      {list.length > 0 && (
        <ul className="divide-line divide-y">
          {list.map((item) => (
            <li key={item.id} className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0">
              <RewardLine
                reward={item}
                hidden={hidden}
                today={todayIso()}
                onEdit={() => setEditing(editing === item.id ? null : item.id)}
              />
              {editing === item.id && !hidden && (
                <RewardForm current={item} onSaved={saved} onCancel={() => setEditing(null)} />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function RewardLine({
  reward,
  hidden,
  today,
  onEdit,
}: {
  reward: api.Reward;
  hidden: boolean;
  today: string;
  onEdit: () => void;
}) {
  const due = reward.expires_on ? expiry(reward.expires_on, today) : null;
  const result = yearResult(reward);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1 text-sm">
      <div className="min-w-0 flex-1 basis-56">
        <h3 className="text-base font-semibold">{reward.name}</h3>
        <p className="text-muted">{KIND_LABEL[reward.kind]}</p>
        {due && reward.expiring && reward.expires_on && (
          <p className={due.urgent || due.past ? "text-warn font-medium" : "text-muted"}>
            {(due.urgent || due.past) && <span aria-hidden="true">⚠ </span>}
            {rewardAmount(reward.kind, reward.expiring, hidden)}: {due.text} (
            {formatDate(reward.expires_on)})
          </p>
        )}
        {result && (
          <p>
            Em {result.year}, voltou {money(reward.returned ?? "0.00")} e a anuidade foi{" "}
            {money(reward.fee ?? "0.00")}:{" "}
            <strong>
              {result.net.startsWith("-")
                ? `custou ${money(result.net.slice(1))}`
                : result.net === "0.00"
                  ? "empatou"
                  : `sobrou ${money(result.net)}`}
            </strong>
          </p>
        )}
      </div>
      <div className="flex items-center gap-3">
        <span className="font-semibold tabular-nums">
          {rewardAmount(reward.kind, reward.balance, hidden)}
        </span>
        {!hidden && (
          <button type="button" onClick={onEdit} className={ROW_ACTION}>
            Editar<span className="sr-only"> {reward.name}</span>
          </button>
        )}
      </div>
    </div>
  );
}

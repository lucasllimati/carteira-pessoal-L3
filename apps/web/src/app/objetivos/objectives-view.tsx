"use client";

import { useState } from "react";

import { GoalsCard } from "@/components/goals-card";
import { MoneyInput } from "@/components/number-input";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { usePortfolio } from "@/components/portfolio-provider";
import { PRIMARY } from "@/components/trade-form";
import { useGoalNumbers } from "@/components/use-goal-numbers";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceAccount, Objective } from "@/lib/api";
import { boxesOf } from "@/lib/boxes";
import { currentMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong, formatShare } from "@/lib/format";
import type { Followed } from "@/lib/goal-pace";
import { todayIso } from "@/lib/forms";
import { DECIMAL_HINT } from "@/lib/forms";
import { addSaved, objectivePace, objectiveView, sharedAccounts } from "@/lib/objectives";

import { ObjectiveForm } from "./objective-form";
import { CARD } from "@/components/ui";

// Botões em forma de link com 44 px de altura de toque (o texto continua pequeno).
const LINK =
  "text-brand inline-flex min-h-11 items-center text-sm font-medium underline-offset-4 hover:underline focus-visible:outline-brand focus-visible:outline-2";

const NONE: Objective[] = [];

export function ObjectivesView() {
  const { data, hidden } = usePortfolio();
  const objectives = useResource(api.listObjectives);
  const accounts = useResource(api.listFinanceAccounts);
  // Um extra: sem as caixinhas, o formulário segue com as contas.
  const holdings = useResource(api.listHoldings);
  const boxes = holdings.state.kind === "ready" ? boxesOf(holdings.state.data) : [];
  const [editing, setEditing] = useState<Objective | "new" | null>(null);
  const known = accounts.state.kind === "ready" ? accounts.state.data : [];

  const list = objectives.state.kind === "ready" ? objectives.state.data : NONE;
  const shared = sharedAccounts(list);
  const numbers = useGoalNumbers(list);
  const categories = useResource(api.listFinanceCategories);
  const spending =
    categories.state.kind === "ready"
      ? categories.state.data.filter((c) => c.kind === "expense" && !c.neutral)
      : [];

  return (
    <div className="flex flex-col gap-5">
      <h1 className="sr-only">Objetivos</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted">
          Viagem, carro, valor num ativo, renda fixa ou um limite de gasto: quanto falta e quando
          chega no ritmo de agora. Valem para você, em todas as carteiras.
        </p>
        <button type="button" onClick={() => setEditing("new")} className={PRIMARY}>
          Novo objetivo
        </button>
      </div>

      {accounts.state.kind === "error" && (
        <p role="alert" className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
          As contas de Finanças não carregaram.{" "}
          <button type="button" onClick={() => void accounts.reload()} className="underline">
            Tentar de novo
          </button>
        </p>
      )}
      {objectives.state.kind === "loading" || accounts.state.kind === "loading" ? (
        <div role="status" aria-label="Carregando os objetivos" className="animate-pulse">
          <div className="bg-surface h-40 rounded-2xl" />
        </div>
      ) : objectives.state.kind === "error" ? (
        <LoadError message={objectives.state.message} onRetry={objectives.reload} />
      ) : objectives.state.data.length === 0 ? (
        <p className="bg-surface text-muted rounded-2xl p-5 text-sm sm:p-6">
          Nenhum objetivo ainda. Crie o primeiro em “Novo objetivo”.
        </p>
      ) : (
        <ul className="grid gap-4 lg:grid-cols-2">
          {objectives.state.data.map((objective) => (
            <Card
              key={objective.id}
              objective={objective}
              accounts={known}
              shared={shared.has(objective.account_id ?? objective.holding_id ?? "")}
              followed={numbers.followed(objective)}
              loading={numbers.loading}
              category={spending.find((c) => c.id === objective.category_id)?.name ?? null}
              hidden={hidden}
              onEdit={() => setEditing(objective)}
              onDeleted={objectives.reload}
            />
          ))}
        </ul>
      )}

      {numbers.failed && (
        <LoadError
          message="O ritmo de algumas metas não carregou agora."
          onRetry={numbers.reload}
        />
      )}
      {numbers.goals && (
        <GoalsCard
          current={numbers.goals.current}
          netWorthHistory={numbers.goals.history}
          incomeMonths={numbers.goals.incomeMonths}
          withoutDollars={numbers.goals.withoutDollars}
          hidden={hidden}
        />
      )}

      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing === "new" ? "Novo objetivo" : "Editar objetivo"}
      >
        {editing !== null && (
          <RevealGate
            key={editing === "new" ? "new" : editing.id}
            hidden={hidden && editing !== "new"}
          >
            <ObjectiveForm
              objective={editing === "new" ? undefined : editing}
              accounts={known}
              boxes={boxes}
              categories={spending}
              tickers={(data?.positions ?? []).map((p) => p.ticker).sort()}
              onSaved={async () => {
                setEditing(null);
                await objectives.reload();
              }}
            />
          </RevealGate>
        )}
      </Modal>
    </div>
  );
}

function Card({
  objective,
  accounts,
  followed,
  loading,
  category,
  shared,
  hidden,
  onEdit,
  onDeleted,
}: {
  objective: Objective;
  accounts: FinanceAccount[];
  followed: Followed | null;
  loading: boolean;
  /** Nome da categoria da meta de gasto. */
  category: string | null;
  shared: boolean;
  hidden: boolean;
  onEdit: () => void;
  onDeleted: () => Promise<void>;
}) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<string | null>(null);
  const view = objectiveView(objective, accounts, todayIso(), followed);
  const pace = objectivePace(objective, followed, currentMonth());
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const width = hidden || view.unknown ? 0 : Math.min(Number(view.pct), 100);

  async function remove() {
    setError(null);
    try {
      await api.deleteObjective(objective.id);
      await onDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível apagar.");
    }
  }

  async function addMore(event: React.FormEvent) {
    event.preventDefault();
    const total = addSaved(objective.saved, adding ?? "");
    if (total === null) {
      setError(`Valor inválido (${DECIMAL_HINT}).`);
      return;
    }
    setError(null);
    try {
      await api.updateObjective(objective.id, {
        name: objective.name,
        target: objective.target,
        saved: total,
        target_month: objective.target_month,
        account_id: objective.account_id,
        holding_id: objective.holding_id,
        follows: objective.follows,
        ticker: objective.ticker,
        category_id: objective.category_id,
      });
      setAdding(null);
      await onDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    }
  }

  return (
    <li className={CARD}>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="font-display text-lg font-semibold break-words">{objective.name}</h2>
        <span className="font-semibold tabular-nums">
          {view.unknown ? "—" : formatShare(view.pct, hidden)}
        </span>
      </div>
      <span aria-hidden="true" className="bg-mist h-2 rounded-full">
        <span
          className={`${followed?.limit && pace && !pace.reached ? "bg-loss" : "bg-brand"} block h-full rounded-full`}
          style={{ width: `${width}%` }}
        />
      </span>
      <p className="text-sm tabular-nums">
        {objective.follows !== null && loading
          ? "calculando…"
          : view.unknown
            ? "saldo indisponível"
            : money(view.current)}{" "}
        {pace && followed?.limit ? "de um limite de" : "de"} {money(objective.target)}
        {view.account && <span className="text-muted"> · saldo de {view.account}</span>}
      </p>
      {followed && (
        <p className="text-muted text-xs">
          {category ? `${category}: ` : ""}
          {followed.source}.
        </p>
      )}
      {pace && followed && !hidden && (
        <PaceText pace={pace} followed={followed} until={objective.target_month} />
      )}
      {shared && (
        <p className="text-muted text-xs">
          Outro objetivo usa o mesmo saldo: ele aparece inteiro em cada um, não somem.
        </p>
      )}
      {/* Oculto, nem "alcançado" ou "vencido": diriam quanto já há. */}
      {!view.unknown && !hidden && !followed && (
        <p className="text-sm">
          {view.reached ? (
            <span className="text-gain font-semibold">✓ Objetivo alcançado</span>
          ) : view.late ? (
            <span className="text-loss font-semibold">
              ! Prazo vencido: faltam {money(view.missing)}
            </span>
          ) : view.dueNow ? (
            <span className="font-semibold">Vence este mês: faltam {money(view.missing)}</span>
          ) : view.perMonth !== null ? (
            <>
              Faltam {money(view.missing)}: <strong>{money(view.perMonth)} por mês</strong> até{" "}
              {formatMonthLong(objective.target_month!)}.
            </>
          ) : (
            <>Faltam {money(view.missing)}.</>
          )}
        </p>
      )}
      {objective.account_id === null &&
        objective.holding_id === null &&
        objective.follows === null &&
        (adding === null ? (
          <button type="button" onClick={() => setAdding("")} className={`${LINK} self-start`}>
            Guardei mais<span className="sr-only"> em {objective.name}</span>
          </button>
        ) : (
          <form onSubmit={(event) => void addMore(event)} className="flex flex-wrap gap-2">
            <label className="sr-only" htmlFor={`add-${objective.id}`}>
              Quanto você guardou a mais (R$)
            </label>
            <MoneyInput
              id={`add-${objective.id}`}
              autoFocus
              value={adding}
              onChange={(event) => setAdding(event.target.value)}
              placeholder="R$ guardado agora"
              className="border-line bg-bg min-h-11 rounded-xl border px-3 text-sm"
            />
            <button type="submit" className={PRIMARY}>
              Somar
            </button>
            <button type="button" onClick={() => setAdding(null)} className={LINK}>
              Cancelar
            </button>
          </form>
        ))}
      <div className="flex flex-wrap gap-4">
        <button type="button" onClick={onEdit} className={LINK}>
          Editar<span className="sr-only"> {objective.name}</span>
        </button>
        {confirming ? (
          <>
            <button
              type="button"
              onClick={() => void remove()}
              className="text-loss text-sm font-semibold underline"
            >
              Confirmar exclusão
            </button>
            <button type="button" onClick={() => setConfirming(false)} className={LINK}>
              Cancelar
            </button>
          </>
        ) : (
          <button type="button" onClick={() => setConfirming(true)} className={LINK}>
            Apagar<span className="sr-only"> {objective.name}</span>
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
    </li>
  );
}

/** Quanto falta e quando chega no ritmo de agora; no gasto, quem chega é quem desce. */
export function PaceText({
  pace,
  followed,
  until,
}: {
  pace: NonNullable<ReturnType<typeof objectivePace>>;
  followed: Followed;
  until: string | null;
}) {
  const money = (value: string) => formatMoney(value, "BRL", false);
  if (pace.reached) {
    return (
      <p className="text-gain text-sm font-semibold">
        ✓ {followed.limit ? "Dentro do limite" : "Meta alcançada"}
      </p>
    );
  }
  const moves = followed.limit ? "cai" : "cresce";
  return (
    <p className="text-sm">
      <strong>
        {followed.limit
          ? `${money(pace.missing)} acima do limite.`
          : `Faltam ${money(pace.missing)}.`}
      </strong>{" "}
      {pace.perMonth === null
        ? "Ainda não há meses bastantes para estimar a data."
        : pace.month === null
          ? /^(-|0\.00$)/.test(pace.perMonth)
            ? `No ritmo atual não ${moves}: sem data para chegar.`
            : "No ritmo atual, levaria mais de 50 anos."
          : `No ritmo atual (${moves} ${money(pace.perMonth)} por mês), chega em ${formatMonthLong(pace.month)}.`}
      {until !== null && (
        <span className={pace.month !== null && pace.month <= until ? "text-gain" : "text-loss"}>
          {" "}
          {pace.month !== null && pace.month <= until ? "✓ Dentro" : "! Fora"} do prazo de{" "}
          {formatMonthLong(until)}.
        </span>
      )}
    </p>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";

import { GoalTypes } from "@/components/goal-types";
import { LoadError } from "@/components/load-error";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { progressPercent } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong, formatShare } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { goalPace, goalProgress } from "@/lib/goals";
import { goalArrival } from "@/lib/pace";

const LABELS: Record<api.GoalKind, string> = {
  net_worth: "Patrimônio líquido",
  passive_income: "Renda passiva por mês",
};

/**
 * Metas salvas em reais: patrimônio líquido e renda passiva (média mensal de proventos),
 * com o quanto falta e o ritmo até o mês-alvo (em reais por mês só no patrimônio). Oculto: sem valores, barra nem
 * edição. `current[kind]` nulo = o número não carregou (a meta aparece sem progresso).
 */
export function GoalsCard({
  current,
  netWorthHistory = null,
  hidden,
}: {
  current: Record<api.GoalKind, string | null>;
  /** Mês a mês do patrimônio: com ele, a meta de patrimônio diz quando chega no ritmo atual. */
  netWorthHistory?: api.NetWorthPoint[] | null;
  hidden: boolean;
}) {
  const goals = useResource(api.listGoals);
  const [editing, setEditing] = useState<api.GoalKind | null>(null);
  if (goals.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-36 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando as metas…</span>
      </div>
    );
  }
  if (goals.state.kind === "error") {
    return (
      <LoadError
        message={`As metas não carregaram: ${goals.state.message}`}
        onRetry={goals.reload}
      />
    );
  }
  const saved = new Map(goals.state.data.map((g) => [g.kind, g]));
  const done = async () => {
    setEditing(null);
    await goals.reload();
  };
  return (
    <section
      aria-labelledby="metas"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <h2 id="metas" className="font-display text-lg font-semibold">
        Metas
      </h2>
      <GoalTypes />
      {(Object.keys(LABELS) as api.GoalKind[]).map((kind) => {
        const goal = saved.get(kind);
        const have = current[kind];
        const progress =
          goal && have !== null
            ? goalProgress(have, goal.target, goal.target_month, currentMonth())
            : null;
        return (
          <div key={kind} className="flex flex-col gap-1.5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-semibold">{LABELS[kind]}</h3>
              {hidden ? (
                <span className="text-muted text-xs">Mostre os valores para editar</span>
              ) : (
                <button
                  type="button"
                  aria-expanded={editing === kind}
                  aria-label={`${goal ? "Ajustar" : "Definir"} meta: ${LABELS[kind]}`}
                  onClick={() => setEditing(editing === kind ? null : kind)}
                  className="text-brand text-sm font-medium hover:underline"
                >
                  {goal ? "Ajustar" : "Definir meta"}
                </button>
              )}
            </div>
            {goal ? (
              <>
                <p className="text-sm tabular-nums">
                  {have === null ? "—" : formatMoney(have, "BRL", hidden)} de{" "}
                  {formatMoney(goal.target, "BRL", hidden)}
                  {goal.target_month ? ` até ${formatMonthLong(goal.target_month)}` : ""}
                </p>
                {progress && !hidden && (
                  <>
                    <div
                      role="progressbar"
                      aria-label={`Meta: ${LABELS[kind]}`}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={Math.min(Number(progress.pct), 100)}
                      className="bg-mist h-2 overflow-hidden rounded-full"
                    >
                      <span
                        className="bg-series-1 block h-full rounded-full"
                        style={{
                          width: `${progressPercent(have!.startsWith("-") ? "0.00" : have!, goal.target)}%`,
                        }}
                      />
                    </div>
                    <p className="text-muted text-sm">
                      {progress.reached
                        ? "Meta alcançada."
                        : `${formatShare(progress.pct)} · faltam ${formatMoney(progress.missing, "BRL", false)}`}
                      {goalPace(kind, progress) && ` · ${goalPace(kind, progress)}`}
                      {progress.dueNow && " · vence este mês"}
                      {progress.late && " · o mês-alvo já passou"}
                    </p>
                    {kind === "net_worth" && !progress.reached && netWorthHistory && (
                      <ArrivalLine
                        arrival={goalArrival(netWorthHistory, goal.target, currentMonth())}
                      />
                    )}
                  </>
                )}
              </>
            ) : (
              <p className="text-muted text-sm">Nenhuma meta definida.</p>
            )}
            {editing === kind && !hidden && <GoalForm kind={kind} goal={goal} onDone={done} />}
          </div>
        );
      })}
      <p className="text-muted text-xs">
        Renda passiva = média mensal dos proventos recebidos nos últimos 12 meses. O &quot;por
        mês&quot; até o mês-alvo divide o que falta, sem rendimento; o &quot;ritmo atual&quot; é
        quanto o patrimônio cresceu (aportes e valorização). Para incluir rendimento, use o{" "}
        <Link href="/analise/simulador" className="text-brand font-medium hover:underline">
          simulador
        </Link>
        .
      </p>
    </section>
  );
}

function GoalForm({
  kind,
  goal,
  onDone,
}: {
  kind: api.GoalKind;
  goal: api.Goal | undefined;
  onDone: () => Promise<void>;
}) {
  const [target, setTarget] = useState(goal?.target.replace(".", ",") ?? "");
  const [month, setMonth] = useState(goal?.target_month ?? "");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ask = useConfirm();

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onDone();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      noValidate
      aria-label={`Meta: ${LABELS[kind]}`}
      className="bg-mist flex flex-wrap items-end gap-3 rounded-xl p-3"
      onSubmit={(event) => {
        event.preventDefault();
        const value = parseDecimalInput(target, 2);
        if (value === null || value.startsWith("-") || /^0(\.0+)?$/.test(value)) {
          setMessage(`Informe o valor da meta (${DECIMAL_HINT}).`);
          return;
        }
        void run(() => api.setGoal(kind, value, month || null));
      }}
    >
      <label className={LABEL}>
        Valor (R$)
        <input
          inputMode="decimal"
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          className={`${FIELD} w-40`}
        />
      </label>
      <label className={LABEL}>
        Até (opcional)
        <input
          type="month"
          value={month}
          onChange={(e) => setMonth(e.target.value)}
          className={`${FIELD} w-40`}
        />
      </label>
      <button type="submit" disabled={busy} className={PRIMARY}>
        Salvar meta
      </button>
      {goal && (
        <button
          type="button"
          disabled={busy}
          onClick={async () => {
            const question =
              "A meta some daqui e dos avisos. Dá para definir de novo quando quiser.";
            if (!(await ask(question, { confirmLabel: "Apagar", title: "Apagar meta" }))) return;
            await run(() => api.deleteGoal(kind));
          }}
          className="text-loss text-sm font-medium hover:underline"
        >
          Apagar meta
        </button>
      )}
      <p role="alert" className="text-loss basis-full text-sm empty:hidden">
        {message ?? ""}
      </p>
    </form>
  );
}

/**
 * "No ritmo atual, chega em ..." pelo crescimento do patrimônio nos últimos 12 meses fechados.
 * Ritmo e o que falta saem da mesma série mensal, em que a bolsa entra pelo custo.
 */
function ArrivalLine({ arrival }: { arrival: ReturnType<typeof goalArrival> }) {
  if (!arrival) return null;
  const pace = `o patrimônio cresceu ${formatMoney(arrival.perMonth, "BRL", false)} por mês nos últimos ${arrival.months} meses fechados, com aportes, renda fixa e contas; a bolsa conta pelo custo`;
  if (arrival.month === null) {
    return (
      <p className="text-sm">
        {arrival.perMonth.startsWith("-") || arrival.perMonth === "0.00"
          ? "No ritmo atual, o patrimônio não está crescendo: a meta não tem data."
          : `No ritmo atual (${pace}), levaria mais de 50 anos.`}
      </p>
    );
  }
  return (
    <p className="text-sm">
      {arrival.missing.startsWith("-") || arrival.missing === "0.00"
        ? "Pelo histórico mês a mês, com a bolsa pelo custo, a meta já está batida: o que falta acima vem das cotações de hoje, abaixo do que você pagou."
        : `No ritmo atual (${pace}), chega em ${formatMonthLong(arrival.month)}.`}
    </p>
  );
}

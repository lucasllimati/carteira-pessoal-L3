"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import type { ClassSlice, RebalanceReminder } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatShare } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { offTarget, reminderInput, reviewDue } from "@/lib/rebalance-reminder";

import { LoadError } from "./load-error";
import { PercentInput } from "./number-input";
import { usePortfolio } from "./portfolio-provider";
import { toField } from "./trade-form";
import { BTN_PRIMARY, BTN_SECONDARY, CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "./ui";
import { useResource } from "./use-resource";

const INTERVALS = [1, 2, 3, 4, 6, 12, 24];

/** Quando avisar que a carteira saiu das metas: por distância e por tempo. */
export function RebalanceCard({
  classes,
  currency,
  hidden,
}: {
  classes: ClassSlice[];
  /** `null` = as metas das duas moedas. */
  currency: CurrencyCode | null;
  hidden: boolean;
}) {
  const { state, reload } = useResource(api.getRebalanceReminder);
  return (
    <section
      id="rebalancear"
      aria-labelledby="rebalancear-titulo"
      className={`${CARD} scroll-mt-24`}
    >
      <div>
        <h2 id="rebalancear-titulo" className={CARD_TITLE}>
          Lembrete de rebalancear
        </h2>
        <p className={SUBTITLE}>
          O app avisa na Visão geral quando uma classe se afasta da meta e quando chega a hora de
          revisar a carteira. A data da revisão aparece também na Agenda.
        </p>
      </div>
      {state.kind === "loading" && (
        <p role="status" className="text-muted text-sm">
          Carregando o lembrete…
        </p>
      )}
      {state.kind === "error" && <LoadError message={state.message} onRetry={reload} />}
      {state.kind === "ready" && (
        <>
          <ReminderForm
            key={`${state.data.distance_points}|${state.data.every_months}`}
            reminder={state.data}
            onSaved={reload}
          />
          <ReminderStatus
            reminder={state.data}
            classes={classes}
            currency={currency}
            hidden={hidden}
          />
        </>
      )}
    </section>
  );
}

function ReminderForm({
  reminder,
  onSaved,
}: {
  reminder: RebalanceReminder;
  onSaved: () => Promise<void>;
}) {
  const { retry } = usePortfolio();
  const [points, setPoints] = useState(
    reminder.distance_points ? toField(reminder.distance_points) : "",
  );
  const [months, setMonths] = useState(reminder.every_months ? String(reminder.every_months) : "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Um intervalo gravado fora da lista continua escolhido.
  const intervals = [...new Set([...INTERVALS, ...(months ? [Number(months)] : [])])].sort(
    (a, b) => a - b,
  );

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      if (err instanceof api.UnauthorizedError) {
        await retry(); // sessão expirada: a moldura leva ao login
        return;
      }
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const input = reminderInput({ points, months });
    if (typeof input === "string") setError(input);
    else void run(() => api.putRebalanceReminder(input));
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <div className="grid gap-3 sm:max-w-xl sm:grid-cols-2">
        <label className={LABEL}>
          Avisar a mais de (pontos da meta)
          <PercentInput
            value={points}
            placeholder="sem aviso"
            onChange={(event) => setPoints(event.target.value)}
            aria-describedby={error ? "rebalancear-erro" : undefined}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Revisar a cada
          <select
            value={months}
            onChange={(event) => setMonths(event.target.value)}
            className={FIELD}
          >
            <option value="">sem aviso</option>
            {intervals.map((n) => (
              <option key={n} value={n}>
                {count(n, "mês", "meses")}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="text-muted text-xs">
        Exemplo: com meta de 30% e aviso de 5 pontos, o app avisa abaixo de 25% ou acima de 35%.
      </p>
      {error && (
        <p id="rebalancear-erro" role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          Salvar lembrete
        </button>
        {reminder.every_months !== null && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(api.markRebalanceReviewed)}
            className={BTN_SECONDARY}
          >
            Já revisei hoje
          </button>
        )}
      </div>
    </form>
  );
}

/** A próxima revisão e as classes longe da meta agora. */
export function ReminderStatus({
  reminder,
  classes,
  currency,
  hidden,
}: {
  reminder: RebalanceReminder;
  classes: ClassSlice[];
  /** `null` = as metas das duas moedas. */
  currency: CurrencyCode | null;
  hidden: boolean;
}) {
  const currencies = currency === null ? (["BRL", "USD"] as const) : [currency];
  const far = currencies.flatMap((each) =>
    offTarget(classes, each, reminder.distance_points).map((row) => ({ ...row, currency: each })),
  );
  const hasTargets = classes.some((c) => currencies.includes(c.currency) && c.target_pct !== null);
  return (
    <div role="status" className="flex flex-col gap-3 text-sm">
      {reminder.next_on && reminder.reviewed_on && (
        <p>
          {reviewDue(reminder, todayIso())
            ? `Era para revisar em ${formatDate(reminder.next_on)}.`
            : `Próxima revisão em ${formatDate(reminder.next_on)}.`}{" "}
          <span className="text-muted">Contando desde {formatDate(reminder.reviewed_on)}.</span>
        </p>
      )}
      {reminder.distance_points !== null &&
        (!hasTargets ? (
          <p className="text-muted">Defina as metas por classe em Posições para o aviso valer.</p>
        ) : hidden ? (
          <p className="text-muted">Escondido junto com os valores.</p>
        ) : far.length === 0 ? (
          <p className="text-gain font-semibold">✓ Nenhuma classe longe da meta.</p>
        ) : (
          <ul className="divide-line divide-y">
            {far.map((row) => (
              <li
                key={`${row.currency}-${row.assetClass}`}
                className="flex flex-wrap justify-between gap-3 py-2"
              >
                <span className="font-semibold">
                  {row.name}
                  {currency === null && (
                    <span className="text-muted font-normal">
                      {row.currency === "BRL" ? " em reais" : " em dólares"}
                    </span>
                  )}
                </span>
                <span className="tabular-nums">
                  {formatShare(row.weight)}{" "}
                  <span className="text-muted">
                    (meta {formatShare(row.target)}, {row.gap.startsWith("-") ? "abaixo" : "acima"})
                  </span>
                </span>
              </li>
            ))}
          </ul>
        ))}
      {(reminder.distance_points !== null || reminder.every_months !== null) && (
        <p className="text-muted text-xs">
          É só um aviso pelas metas que você definiu. Não é recomendação de compra nem de venda.
        </p>
      )}
    </div>
  );
}

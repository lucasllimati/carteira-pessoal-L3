"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  challengeLimit,
  challengeOptions,
  daysLeft,
  monthChallenges,
  usualSpending,
  USUAL_MONTHS,
  type Challenge,
} from "@/lib/challenges";
import { divideMoney, progressPercent, subtractMoney } from "@/lib/decimal";
import { currentMonth, type FinanceCategory } from "@/lib/finance";
import { formatMoney, formatMonthLong, isNegative } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";

const CUTS = [10, 20, 30, 50];

/** No Orçamento: os desafios do mês e, no mês em curso, o formulário para criar outro. */
export function MonthChallenges({
  month,
  lines,
  categories,
  hidden,
  onChanged,
}: {
  month: string;
  lines: api.BudgetLine[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const load = useCallback(() => api.getSpendingHistory(month), [month]);
  const history = useResource(load);
  if (history.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-32 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando os desafios…</span>
      </div>
    );
  }
  if (history.state.kind === "error") {
    return <LoadError message={history.state.message} onRetry={history.reload} />;
  }
  const usual = usualSpending(history.state.data, month);
  const challenges = monthChallenges(lines, usual);
  const current = month === currentMonth();
  if (!current && challenges.length === 0) return null;
  return (
    <section aria-labelledby="fin-challenges" className={CARD}>
      <div>
        <h2 id="fin-challenges" className={CARD_TITLE}>
          Desafios do mês
        </h2>
        <p className={SUBTITLE}>
          Gastar menos do que o costume numa categoria, só em {formatMonthLong(month)}. No mês
          seguinte volta o orçamento de sempre, e o resultado fica no Fechamento.
        </p>
      </div>
      <ChallengeList
        challenges={challenges}
        categories={categories}
        today={current ? todayIso() : null}
        hidden={hidden}
        onGiveUp={
          current
            ? async (id) => {
                await api.deleteBudget(id, month);
                await onChanged();
              }
            : undefined
        }
      />
      {current &&
        (hidden ? (
          <p className="text-muted text-sm">Mostre os valores para criar um desafio.</p>
        ) : (
          <NewChallenge
            options={challengeOptions(lines, usual)}
            categories={categories}
            onCreate={async (id, limit) => {
              await api.setBudget(id, limit, month);
              await onChanged();
            }}
          />
        ))}
    </section>
  );
}

/** No Fechamento: como terminaram os desafios; sem nenhum (ou se a leitura falhar), some. */
export function ChallengeResults({ month, hidden }: { month: string; hidden: boolean }) {
  const load = useCallback(async () => {
    const budget = await api.getMonthBudget(month);
    // Quase sempre não há valor só do mês: nesse caso nem lê o resto.
    if (!budget.lines.some((l) => l.month_only)) return { month, challenges: [], categories: [] };
    const [history, categories] = await Promise.all([
      api.getSpendingHistory(month),
      api.listFinanceCategories(),
    ]);
    return {
      month,
      challenges: monthChallenges(budget.lines, usualSpending(history, month)),
      categories,
    };
  }, [month]);
  const results = useResource(load);
  if (results.state.kind !== "ready") return null;
  const data = results.state.data;
  // Ao trocar de mês, a resposta anterior fica no estado até a nova chegar.
  if (data.month !== month || data.challenges.length === 0) return null;
  return (
    <section aria-labelledby="fech-challenges" className={CARD}>
      <h2 id="fech-challenges" className={CARD_TITLE}>
        Desafios do mês
      </h2>
      <ChallengeList
        challenges={data.challenges}
        categories={data.categories}
        today={month === currentMonth() ? todayIso() : null}
        hidden={hidden}
      />
    </section>
  );
}

/** Como está (mês em curso, com `today`) ou como terminou (mês fechado). */
export function challengeStatus(item: Challenge, today: string | null): string {
  if (today !== null) return item.over ? "Passou do limite" : "Dentro do limite";
  return item.over ? "Não deu desta vez" : "Cumprido";
}

export function ChallengeList({
  challenges,
  categories,
  today,
  hidden,
  onGiveUp,
}: {
  challenges: Challenge[];
  categories: FinanceCategory[];
  today: string | null;
  hidden: boolean;
  onGiveUp?: (categoryId: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  if (challenges.length === 0) {
    return <p className="text-muted text-sm">Nenhum desafio neste mês.</p>;
  }

  async function giveUp(id: string) {
    setBusy(true);
    setMessage("");
    try {
      await onGiveUp?.(id);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <ul className="divide-line flex flex-col divide-y text-sm">
        {challenges.map((item) => {
          const name = names.get(item.categoryId) ?? "Categoria";
          const saved = subtractMoney(item.usual, item.spent);
          return (
            <li key={item.categoryId} className="flex flex-col gap-2 py-3">
              <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="font-medium">
                  {name}
                  {!hidden && `: ${item.cut}% menos`}
                </span>
                <span className="tabular-nums">
                  {money(item.spent)} de {money(item.limit)}
                </span>
              </p>
              <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                {!hidden && (
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${progressPercent(item.spent, item.limit)}%`,
                      background: item.over ? "var(--loss)" : "var(--gain)",
                    }}
                  />
                )}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                {hidden ? (
                  <p>Situação oculta</p>
                ) : (
                  <p>
                    <span className={item.over ? "text-loss font-medium" : "font-medium"}>
                      {challengeStatus(item, today)}
                    </span>
                    <span className="text-muted">
                      {item.over
                        ? `: ${money(item.over)} acima do limite.`
                        : today !== null
                          ? `: cabem mais ${money(item.left)}, ou ${money(divideMoney(item.left, daysLeft(today)))} por dia (${count(daysLeft(today), "dia")} com hoje).`
                          : `: ${money(saved)} a menos do que o costume.`}{" "}
                      O costume é {money(item.usual)}.
                    </span>
                  </p>
                )}
                {onGiveUp && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void giveUp(item.categoryId)}
                    aria-label={`Desistir do desafio de ${name}`}
                    className="text-loss min-h-11 font-medium hover:underline sm:min-h-0"
                  >
                    Desistir
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message}
      </p>
    </>
  );
}

export function NewChallenge({
  options,
  categories,
  onCreate,
}: {
  options: ReturnType<typeof challengeOptions>;
  categories: FinanceCategory[];
  onCreate: (categoryId: string, limit: string) => Promise<void>;
}) {
  const [chosen, setChosen] = useState("");
  const [cut, setCut] = useState(20);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const option = options.find((o) => o.categoryId === chosen) ?? options[0];
  if (!option) {
    return (
      <p className="text-muted text-sm">
        Para sugerir um limite, é preciso ter gastos com categoria em algum dos {USUAL_MONTHS} meses
        anteriores.
      </p>
    );
  }
  const limit = challengeLimit(option.usual, cut);
  // O desafio troca o orçamento só neste mês: nunca para um valor maior que o de sempre.
  const looser = option.budget !== null && !isNegative(subtractMoney(limit, option.budget));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      await onCreate(option.categoryId, limit);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => void save(event)}
      aria-label="Novo desafio"
      className="bg-mist flex flex-wrap items-end gap-3 rounded-xl p-3"
    >
      <label className={LABEL}>
        Categoria
        <select
          value={option.categoryId}
          onChange={(e) => setChosen(e.target.value)}
          className={FIELD}
        >
          {options.map((o) => (
            <option key={o.categoryId} value={o.categoryId}>
              {names.get(o.categoryId) ?? "Categoria"}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Gastar menos
        <select value={cut} onChange={(e) => setCut(Number(e.target.value))} className={FIELD}>
          {CUTS.map((c) => (
            <option key={c} value={c}>
              {c}%
            </option>
          ))}
        </select>
      </label>
      <button type="submit" disabled={busy || looser} className={BTN_PRIMARY}>
        Começar desafio
      </button>
      <p role="status" className="basis-full text-sm">
        {looser
          ? `O orçamento de todo mês (${formatMoney(option.budget ?? "0.00", "BRL")}) já é menor ou igual a esse limite. Escolha um corte maior.`
          : `Limite de ${formatMoney(limit, "BRL")} no mês. O costume é ${formatMoney(option.usual, "BRL")}, pela média dos últimos meses com gasto (até ${USUAL_MONTHS}).`}
      </p>
      <p role="alert" className="text-loss basis-full text-sm empty:hidden">
        {message}
      </p>
    </form>
  );
}

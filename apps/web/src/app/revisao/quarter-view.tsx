"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { ALL_CLASSES, ClassFilter } from "@/components/class-filter";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, CARD, CARD_TITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { type ClassInCurrency, classKey, classNameOf, heldClasses } from "@/lib/class-key";
import { percentOf, subtractMoney, toCents } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import { formatMoney, formatMonth, formatPercent, formatShare } from "@/lib/format";
import { objectiveView } from "@/lib/objectives";
import { readOwn, writeOwn } from "@/lib/person-store";
import {
  closedQuarter,
  quarterIncome,
  quarterMoney,
  quarterMonths,
  quarterReturn,
  shiftQuarter,
} from "@/lib/quarter";
import { moreOrLess } from "@/lib/month-average";
import { offTarget } from "@/lib/rebalance-reminder";
import { todayIso } from "@/lib/forms";
import { whenFree } from "@/lib/when-free";

const DONE_KEY = "carteira:quarter-review";
/** Sem lembrete de rebalancear, uma classe a mais de 5 pontos da meta já merece um olhar. */
const DEFAULT_POINTS = "5.00";
const STEPS = 6;

/** Revisão do trimestre (ideia D4): seis passos, cada um com os números e onde agir. */
export function QuarterView() {
  const { data, session, activePortfolio } = usePortfolio();
  const [chosen, setChosen] = useState<string | null>(null);
  const classes = heldClasses(data?.positions ?? [], data?.custom_classes);
  const assetClass = classes.find((c) => classKey(c) === chosen) ?? null;
  const last = closedQuarter(currentMonth());
  const [quarter, setQuarter] = useState(last);
  const email = session.kind === "signed-in" ? session.account.email : "";
  return (
    <div className="flex flex-col gap-6 print:gap-3">
      <h1 className="sr-only">Revisão do trimestre</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="hidden text-lg font-semibold print:block">
          Revisão do {quarter.label}
          {activePortfolio ? ` · ${activePortfolio.name}` : ""}
        </p>
        <p className="text-muted text-sm print:hidden">
          Seis passos para olhar o trimestre com calma e decidir o que mudar. Leva uns minutos.
        </p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 print:hidden">
          <ClassFilter
            classes={classes}
            value={assetClass && classKey(assetClass)}
            onChange={(next) => setChosen(next === ALL_CLASSES ? null : next)}
          />
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setQuarter(shiftQuarter(quarter, -1))}
              aria-label="Trimestre anterior"
              className={BTN_SECONDARY}
            >
              ‹
            </button>
            <span aria-live="polite" className="text-sm font-semibold">
              {quarter.label}
            </span>
            <button
              type="button"
              disabled={quarter.key === last.key}
              onClick={() => setQuarter(shiftQuarter(quarter, 1))}
              aria-label="Próximo trimestre"
              className={BTN_SECONDARY}
            >
              ›
            </button>
          </div>
          <button type="button" onClick={() => window.print()} className={BTN_SECONDARY}>
            Imprimir ou salvar em PDF
          </button>
        </div>
      </div>
      {assetClass && (
        <p role="status" className="text-muted -mt-3 text-xs">
          Os passos 1 e 3 mostram só {classNameOf(assetClass)}; os outros são do dinheiro todo.
        </p>
      )}
      <Steps key={quarter.key} quarter={quarter} email={email} assetClass={assetClass} />
    </div>
  );
}

function Steps({
  quarter,
  email,
  assetClass,
}: {
  quarter: ReturnType<typeof closedQuarter>;
  email: string;
  assetClass: ClassInCurrency | null;
}) {
  const storageKey = `${DONE_KEY}:${quarter.key}`;
  // A tela só monta com sessão, no navegador.
  const [done, setDone] = useState(
    () => new Set((readOwn(storageKey, email) ?? "").split(",").filter(Boolean)),
  );
  function toggle(step: string) {
    const next = new Set(done);
    if (!next.delete(step)) next.add(step);
    writeOwn(storageKey, email, [...next].join(","));
    setDone(next);
  }
  const step = (key: string) => ({ done: done.has(key), onToggle: () => toggle(key) });
  return (
    <>
      <p role="status" className="text-sm font-medium print:hidden">
        {done.size >= STEPS
          ? "Revisão completa. Até o próximo trimestre!"
          : `${done.size} de ${STEPS} passos conferidos`}
      </p>
      <ol className="flex flex-col gap-4 print:gap-3">
        <ReturnStep quarter={quarter} assetClass={assetClass} {...step("retorno")} />
        <MoneyStep quarter={quarter} {...step("dinheiro")} />
        <IncomeStep quarter={quarter} {...step("proventos")} />
        <TargetsStep assetClass={assetClass} {...step("metas")} />
        <ObjectivesStep {...step("objetivos")} />
        <Step number={6} title="Decida o que mudar" screenOnly {...step("mudar")}>
          <p>Uma ou duas mudanças pequenas já bastam. Alguns lugares para agir:</p>
          <ul className="flex flex-col gap-1">
            <Go href="/metas">Ajustar o aporte de cada mês</Go>
            <Go href="/financas?aba=orcamento">Mudar o limite de uma categoria</Go>
            <Go href="/analise/risco#rebalancear">Marcar a data da próxima revisão</Go>
          </ul>
        </Step>
      </ol>
      <p className="text-muted text-xs">
        <span className="print:hidden">As marcas ficam só neste navegador. </span>Nada aqui é
        recomendação de compra ou de venda.
      </p>
    </>
  );
}

type StepState = { done: boolean; onToggle: () => void };

export function Step({
  number,
  title,
  done,
  onToggle,
  screenOnly = false,
  children,
}: StepState & {
  number: number;
  title: string;
  /** Só atalhos: não sai no papel. */
  screenOnly?: boolean;
  children: React.ReactNode;
}) {
  const id = `passo-${number}`;
  return (
    <li className={screenOnly ? "print:hidden" : "break-inside-avoid"}>
      <section aria-labelledby={id} className={`${CARD} print:gap-2 print:p-4`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id={id} className={CARD_TITLE}>
            {number}. {title}
          </h2>
          <label className="flex min-h-11 items-center gap-2 text-sm font-medium sm:min-h-8 print:hidden">
            <input
              type="checkbox"
              checked={done}
              onChange={onToggle}
              aria-describedby={id}
              className="accent-brand size-4"
            />
            Conferi
          </label>
        </div>
        <div className="flex flex-col gap-2 text-sm">{children}</div>
      </section>
    </li>
  );
}

function Go({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <li className="print:hidden">
      <Link
        href={href}
        className="text-brand inline-flex min-h-11 items-center font-medium underline-offset-4 hover:underline sm:min-h-8"
      >
        {children}
      </Link>
    </li>
  );
}

const Loading = () => (
  <div role="status" className="bg-mist h-10 animate-pulse rounded-lg">
    <span className="sr-only">Carregando…</span>
  </div>
);

function ReturnStep({
  quarter,
  assetClass,
  ...state
}: StepState & {
  quarter: Parameters<typeof quarterMoney>[1];
  assetClass: ClassInCurrency | null;
}) {
  const { quotes, hidden, data } = usePortfolio();
  const money = assetClass?.currency ?? "BRL";
  const dollars = data?.summary.some((item) => item.currency === "USD") ?? false;
  const load = useCallback(
    () =>
      quotes
        ? // Uma classe sai na moeda dela: a do exterior em dólar não tem o CDI ao lado.
          whenFree(() =>
            api.getReturns(money, true, null, dollars && !assetClass, false, null, assetClass),
          )
        : Promise.resolve(null),
    [quotes, dollars, money, assetClass],
  );
  const returns = useResource(load);
  const found =
    returns.state.kind === "ready" && returns.state.data
      ? quarterReturn(returns.state.data.months, quarter)
      : null;
  return (
    <Step
      number={1}
      title={assetClass ? `Quanto rendeu: ${classNameOf(assetClass)}` : "Quanto a bolsa rendeu"}
      {...state}
    >
      {!quotes ? (
        <p>Ligue as cotações em Posições para ver a rentabilidade.</p>
      ) : returns.state.kind === "loading" ? (
        <Loading />
      ) : returns.state.kind === "error" ? (
        <LoadError message={returns.state.message} onRetry={returns.reload} />
      ) : found === null ? (
        <p>Sem dados da bolsa neste trimestre.</p>
      ) : (
        <p>
          <strong className="text-lg tabular-nums">{formatPercent(found.portfolio, hidden)}</strong>
          {found.cdi !== null && (
            <> no trimestre, contra {formatPercent(found.cdi, hidden)} do CDI</>
          )}
          {money === "USD" && " no trimestre, em dólar"}
          {found.months < 3 && ` (só ${found.months === 1 ? "1 mês" : "2 meses"} com bolsa)`}.
        </p>
      )}
      <p className="text-muted">
        Um trimestre é pouco para julgar um investimento. Olhe também os 12 meses.
      </p>
      <ul>
        <Go href="/analise">Ver a rentabilidade contra os índices</Go>
      </ul>
    </Step>
  );
}

function MoneyStep({
  quarter,
  ...state
}: StepState & { quarter: Parameters<typeof quarterMoney>[1] }) {
  const { hidden } = usePortfolio();
  const end = quarter.months[2];
  // A série traz seis meses até `end`: este trimestre e o anterior.
  const load = useCallback(() => api.getFinanceSummary(end), [end]);
  const finance = useResource(load);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const trend = finance.state.kind === "ready" ? finance.state.data.trend : [];
  const now = quarterMoney(trend, quarter);
  const before = quarterMoney(trend, shiftQuarter(quarter, -1));
  const kept = now && toCents(now.income) > BigInt(0) ? percentOf(now.leftover, now.income) : null;
  return (
    <Step number={2} title="Quanto entrou e saiu" {...state}>
      {finance.state.kind === "loading" ? (
        <Loading />
      ) : finance.state.kind === "error" ? (
        <LoadError message={finance.state.message} onRetry={finance.reload} />
      ) : now === null ? (
        <p>Sem movimento em Finanças neste trimestre.</p>
      ) : (
        <>
          <p>
            Entrou {money(now.income)} e saiu {money(now.expense)}.{" "}
            <strong>
              {now.leftover.startsWith("-")
                ? `Faltou ${money(now.leftover.slice(1))}`
                : `Sobrou ${money(now.leftover)}`}
            </strong>
            {kept !== null &&
              !kept.startsWith("-") &&
              `, ${formatShare(kept, hidden)} do que entrou`}
            .
          </p>
          {before && (
            <p className="text-muted">
              No trimestre anterior, saiu {money(before.expense)} e{" "}
              {before.leftover.startsWith("-")
                ? `faltou ${money(before.leftover.slice(1))}`
                : `sobrou ${money(before.leftover)}`}
              .
            </p>
          )}
          <div
            role="region"
            aria-label="Dinheiro mês a mês"
            tabIndex={0}
            className="overflow-x-auto print:overflow-visible"
          >
            <table className="w-full text-xs tabular-nums sm:text-sm print:text-sm">
              <caption className="sr-only">Entrou, saiu e sobrou em cada mês</caption>
              <thead>
                <tr className="text-muted border-line border-b text-right">
                  <th scope="col" className="py-2 pr-2 text-left font-medium sm:pr-3">
                    Mês
                  </th>
                  <th scope="col" className="py-2 pr-2 font-medium sm:pr-3">
                    Entrou
                  </th>
                  <th scope="col" className="py-2 pr-2 font-medium sm:pr-3">
                    Saiu
                  </th>
                  <th scope="col" className="py-2 font-medium">
                    Sobrou
                  </th>
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {quarterMonths(trend, quarter).map((row) => (
                  <tr key={row.month} className="text-right whitespace-nowrap">
                    <th scope="row" className="py-2 pr-2 text-left font-medium sm:pr-3">
                      {formatMonth(row.month)}
                    </th>
                    <td className="py-2 pr-2 sm:pr-3">{money(row.income)}</td>
                    <td className="py-2 pr-2 sm:pr-3">{money(row.expense)}</td>
                    <td className="py-2">{money(row.leftover)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <ul>
        <Go href="/financas?aba=orcamento">Comparar com o orçamento</Go>
      </ul>
    </Step>
  );
}

function IncomeStep({
  quarter,
  ...state
}: StepState & { quarter: Parameters<typeof quarterIncome>[1] }) {
  const { hidden } = usePortfolio();
  const income = useResource(api.getIncome);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const events = income.state.kind === "ready" ? income.state.data.events : [];
  const now = quarterIncome(events, quarter, todayIso());
  const before = quarterIncome(events, shiftQuarter(quarter, -1), todayIso());
  return (
    <Step number={3} title="Quanto os proventos pagaram" {...state}>
      {income.state.kind === "loading" ? (
        <Loading />
      ) : income.state.kind === "error" ? (
        <LoadError message={income.state.message} onRetry={income.reload} />
      ) : now === "0.00" && before === "0.00" ? (
        <p>Nenhum provento em reais neste trimestre nem no anterior.</p>
      ) : (
        <p>
          <strong className="text-lg tabular-nums">{money(now)}</strong> no trimestre:{" "}
          {moreOrLess(subtractMoney(now, before), money) ?? "igual ao"}
          {now !== before && " do que no"} trimestre anterior ({money(before)}).
        </p>
      )}
      <ul>
        <Go href="/proventos">Ver quem pagou</Go>
      </ul>
    </Step>
  );
}

function TargetsStep({ assetClass, ...state }: StepState & { assetClass: ClassInCurrency | null }) {
  const { data, hidden } = usePortfolio();
  const reminder = useResource(api.getRebalanceReminder);
  const points =
    (reminder.state.kind === "ready" ? reminder.state.data.distance_points : null) ??
    DEFAULT_POINTS;
  const classes = (data?.classes ?? []).filter(
    (item) => assetClass === null || classKey(item) === classKey(assetClass),
  );
  const withTarget = classes.some((item) => item.target_pct !== null);
  const away = (["BRL", "USD"] as const).flatMap((currency) =>
    offTarget(classes, currency, points).map((item) => ({ ...item, currency })),
  );
  return (
    <Step number={4} title="Perto das metas?" {...state}>
      {!data ? (
        <p>Sem carteira para comparar.</p>
      ) : !withTarget ? (
        <p>
          {assetClass
            ? `Você ainda não definiu quanto quer em ${classNameOf(assetClass)}.`
            : "Você ainda não definiu quanto quer em cada classe."}
        </p>
      ) : away.length === 0 ? (
        <p>
          Sim: {assetClass ? `${classNameOf(assetClass)} não está` : "nenhuma classe está"} a mais
          de {formatShare(points)} da meta.
        </p>
      ) : (
        <ul className="flex flex-col gap-1">
          {away.map((item) => (
            <li key={`${item.currency}-${item.assetClass}`}>
              <strong>{item.name}</strong>
              {item.currency === "USD" && " (em dólar)"}: {formatShare(item.weight, hidden)}, com
              meta de {formatShare(item.target, hidden)}
            </li>
          ))}
        </ul>
      )}
      <p className="text-muted">É o retrato de hoje, não o do fim do trimestre.</p>
      <ul>
        <Go href={withTarget ? "/analise/oportunidades" : "/carteira"}>
          {withTarget ? "Ver o que aproxima das metas" : "Definir as metas"}
        </Go>
      </ul>
    </Step>
  );
}

function ObjectivesStep(state: StepState) {
  const { hidden } = usePortfolio();
  const objectives = useResource(api.listObjectives);
  const accounts = useResource(api.listFinanceAccounts);
  const failed = [objectives, accounts].find((item) => item.state.kind === "error");
  const list = objectives.state.kind === "ready" ? objectives.state.data : [];
  const known = accounts.state.kind === "ready" ? accounts.state.data : [];
  return (
    <Step number={5} title="Os objetivos andaram?" {...state}>
      {failed && failed.state.kind === "error" ? (
        <LoadError message={failed.state.message} onRetry={failed.reload} />
      ) : objectives.state.kind === "loading" || accounts.state.kind === "loading" ? (
        <Loading />
      ) : list.length === 0 ? (
        <p>Você ainda não tem objetivos com valor e prazo.</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {list.map((item) => {
            const view = objectiveView(item, known, todayIso());
            return (
              <li key={item.id}>
                <strong>{item.name}</strong>:{" "}
                {view.unknown
                  ? item.follows
                    ? "veja o andamento em Objetivos"
                    : "a conta ligada não carregou"
                  : `${formatMoney(view.current, "BRL", hidden)} de ${formatMoney(item.target, "BRL", hidden)}`}
                {!view.unknown && !hidden && ` (${formatShare(view.pct)})`}
              </li>
            );
          })}
        </ul>
      )}
      <ul>
        <Go href="/objetivos">
          {list.length === 0 ? "Criar um objetivo" : "Atualizar os objetivos"}
        </Go>
      </ul>
    </Step>
  );
}

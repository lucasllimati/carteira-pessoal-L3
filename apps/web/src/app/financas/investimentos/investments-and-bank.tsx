"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, BTN_PRIMARY, CARD, CARD_TITLE, ROW_ACTION, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { STATUS_TEXT, statusOf, waiting } from "@/lib/investment-matches";
import { count } from "@/lib/plural";

import { MonthNav } from "../finance-view";

/** Os proventos, os DARFs e os aportes do mês, cada um com o lançamento do banco. */
export function InvestmentsAndBank() {
  const { hidden } = usePortfolio();
  const [month, setMonth] = useState(todayIso().slice(0, 7));
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <h1 className="sr-only">Investimentos e banco</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/financas?aba=conciliar" className={BTN_LINK}>
          Voltar para Finanças
        </Link>
        <MonthNav month={month} onChange={setMonth} />
      </div>
      <p className="text-muted text-sm">
        Se o provento caiu, se o DARF saiu e se o que você mandou para a corretora virou
        investimento. O app acha pelo valor exato e pela data; nada muda sem o seu OK.
      </p>
      <Month key={month} month={month} hidden={hidden} />
    </div>
  );
}

function Month({ month, hidden }: { month: string; hidden: boolean }) {
  const load = useCallback(() => api.getInvestmentMatches(month), [month]);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.kind === "loading") {
    return <Pulse label="Procurando no banco…" className="bg-surface h-96 rounded-2xl" />;
  }

  async function accept(ids: string[]) {
    setBusy(true);
    setMessage(null);
    try {
      await api.acceptInvestmentMatches(month, ids);
      await reload();
      setMessage({
        ok: true,
        text: `${count(ids.length, "lançamento conferido", "lançamentos conferidos")}.`,
      });
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p
        role={message?.ok === false ? "alert" : "status"}
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-gain"}`}
      >
        {message?.text ?? ""}
      </p>
      <MatchesReport
        data={state.data}
        month={month}
        today={todayIso()}
        hidden={hidden}
        busy={busy}
        onAccept={(ids) => void accept(ids)}
      />
    </>
  );
}

export function MatchesReport({
  data,
  month,
  today,
  hidden,
  busy,
  onAccept,
}: {
  data: api.InvestmentMatches;
  month: string;
  today: string;
  hidden: boolean;
  busy: boolean;
  onAccept: (ids: string[]) => void;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const ids = waiting(data);
  const ok = (entry: api.FinanceTransaction, label: string) => (
    <button
      type="button"
      disabled={busy}
      onClick={() => onAccept([entry.id])}
      className={ROW_ACTION}
    >
      É este<span className="sr-only">: {label}</span>
    </button>
  );
  return (
    <>
      {ids.length > 0 && (
        <button
          type="button"
          disabled={busy}
          onClick={() => onAccept(ids)}
          className={`${BTN_PRIMARY} self-start`}
        >
          Confirmar {count(ids.length, "achado", "achados")}
        </button>
      )}

      <section aria-labelledby="proventos-banco" className={CARD}>
        <div>
          <h2 id="proventos-banco" className={CARD_TITLE}>
            Proventos
          </h2>
          <p className={SUBTITLE}>
            O OK põe o lançamento em Rendimentos, com o nome do ativo. O que cai na corretora só
            aparece se ela for uma das suas contas.
          </p>
        </div>
        {data.incomes.length === 0 ? (
          <p className="text-muted text-sm">
            Nenhum provento em reais em {formatMonthLong(month)}.
          </p>
        ) : (
          <ul className="divide-line divide-y text-sm">
            {data.incomes.map((item, index) => {
              const status = statusOf(item.entry, item.pay_date, today);
              return (
                <Row
                  key={`${item.ticker}-${item.pay_date}-${index}`}
                  title={item.ticker}
                  detail={`${formatDate(item.pay_date)}${item.estimated ? " · estimado" : ""}`}
                  status={STATUS_TEXT[status]}
                  entry={item.entry}
                  amount={money(item.amount)}
                  action={status === "found" && item.entry && ok(item.entry, item.ticker)}
                />
              );
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="aportes-banco" className={CARD}>
        <div>
          <h2 id="aportes-banco" className={CARD_TITLE}>
            Aportes
          </h2>
          <p className={SUBTITLE}>
            O dinheiro costuma ir antes e virar várias compras, então a comparação é pelo mês.
          </p>
        </div>
        <dl className="grid grid-cols-2 gap-3">
          <div>
            <dt className="text-muted text-sm">Saiu do banco para guardar ou investir</dt>
            <dd className="font-semibold tabular-nums">{money(data.sent)}</dd>
          </div>
          <div>
            <dt className="text-muted text-sm">Virou investimento</dt>
            <dd className="font-semibold tabular-nums">{money(data.invested)}</dd>
          </div>
        </dl>
        {data.to_confirm.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold">Parecem ir para a corretora</h3>
            <ul className="divide-line divide-y text-sm">
              {data.to_confirm.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                  <span className="min-w-0 break-words">
                    <span className="block font-medium">{entryOf(item).name}</span>
                    <span className="text-muted">
                      {formatDate(item.posted_on)} · {money(item.amount.replace("-", ""))}
                    </span>
                  </span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onAccept([item.id])}
                    className={`${ROW_ACTION} shrink-0`}
                  >
                    Foi para investir<span className="sr-only">: {entryOf(item).name}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {data.sent_entries.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">
              Ver {count(data.sent_entries.length, "lançamento", "lançamentos")}
            </summary>
            <ul className="divide-line divide-y">
              {data.sent_entries.map((item) => (
                <li key={item.id} className="flex justify-between gap-3 py-2.5">
                  <span className="min-w-0 break-words">
                    {entryOf(item).name}
                    <span className="text-muted"> · {formatDate(item.posted_on)}</span>
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {!hidden && (item.amount.startsWith("-") ? "saiu " : "voltou ")}
                    {money(item.amount.replace("-", ""))}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <section aria-labelledby="darf-banco" className={CARD}>
        <div>
          <h2 id="darf-banco" className={CARD_TITLE}>
            DARF
          </h2>
          <p className={SUBTITLE}>
            Se o DARF ainda está em aberto no app, o OK também o marca como pago, na data do
            lançamento. Pagou com multa ou juros? Marque em{" "}
            <Link href="/imposto" className="text-brand font-medium underline underline-offset-4">
              Imposto de renda
            </Link>
            .
          </p>
        </div>
        {data.darfs.length === 0 ? (
          <p className="text-muted text-sm">
            Nenhum DARF pago ou vencendo em {formatMonthLong(month)}.
          </p>
        ) : (
          <ul className="divide-line divide-y text-sm">
            {data.darfs.map((item) => {
              const done = item.paid_on !== null && item.entry?.reconciled;
              const label = `DARF de ${formatMonthLong(item.period)}`;
              return (
                <Row
                  key={item.period}
                  title={label}
                  detail={
                    item.paid_on
                      ? `pago em ${formatDate(item.paid_on)}`
                      : `vence em ${formatDate(item.due_date ?? "")}`
                  }
                  status={
                    item.entry
                      ? done
                        ? STATUS_TEXT.confirmed
                        : STATUS_TEXT.found
                      : "Sem saída com esse valor nas suas contas"
                  }
                  entry={item.entry}
                  amount={money(item.amount)}
                  action={!done && item.entry && ok(item.entry, label)}
                />
              );
            })}
          </ul>
        )}
      </section>
    </>
  );
}

function Row({
  title,
  detail,
  status,
  entry,
  amount,
  action,
}: {
  title: string;
  detail: string;
  status: string;
  entry: api.FinanceTransaction | null;
  amount: string;
  action: React.ReactNode;
}) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-2.5">
      <span className="min-w-0 flex-1 basis-52 break-words">
        <span className="block font-medium">{title}</span>
        <span className="text-muted block">{detail}</span>
        <span className={entry ? "block" : "text-muted block"}>
          {status}
          {entry && `: ${entryOf(entry).name}, ${formatDate(entry.posted_on)}`}
        </span>
      </span>
      <span className="flex items-center gap-3">
        <span className="tabular-nums">{amount}</span>
        {action}
      </span>
    </li>
  );
}

"use client";

import { useState } from "react";

import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import {
  BTN_LINK,
  BTN_PRIMARY,
  CARD,
  CARD_TITLE,
  CHIP,
  ROW_ACTION,
  ROW_LINK,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { duration, loanTotals, ratePct } from "@/lib/loans";

import { InstallmentTable, PrepayForm } from "./loan-details";
import { LoanForm } from "./loan-form";
import { LoanOrderCard } from "./loan-order-card";

type Panel = "prepay" | "table" | "edit";

/**
 * Dívidas e financiamentos (ideia B2, ADR 0034): quanto ainda deve, quanto vai de juros e se
 * vale adiantar. A conta sai do contrato que a pessoa informa.
 */
export function LoansTab({ hidden }: { hidden: boolean }) {
  const loans = useResource(api.listLoans);
  const [adding, setAdding] = useState(false);
  if (loans.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-[85svh] animate-pulse rounded-2xl">
        <span className="sr-only">Carregando as dívidas…</span>
      </div>
    );
  }
  if (loans.state.kind === "error") {
    return <LoadError message={loans.state.message} onRetry={loans.reload} />;
  }
  return (
    <LoanList
      loans={loans.state.data}
      hidden={hidden}
      adding={adding}
      onAdding={setAdding}
      onChanged={async () => {
        setAdding(false);
        await loans.reload();
      }}
    />
  );
}

export function LoanList({
  loans,
  hidden,
  adding,
  onAdding,
  onChanged,
}: {
  loans: api.Loan[];
  hidden: boolean;
  adding: boolean;
  onAdding: (open: boolean) => void;
  onChanged: () => Promise<void>;
}) {
  const totals = loanTotals(loans);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="dividas" className={CARD}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1 basis-64">
            <h2 id="dividas" className={CARD_TITLE}>
              Dívidas e financiamentos
            </h2>
            <p className={SUBTITLE}>
              {loans.length === 0
                ? "Cadastre um empréstimo ou financiamento e veja quanto ainda deve, quanto vai de juros e se vale adiantar parcelas."
                : "O que falta pagar, com as parcelas vencidas contadas como pagas."}
            </p>
          </div>
          {!adding && (
            <button type="button" onClick={() => onAdding(true)} className={BTN_PRIMARY}>
              Adicionar dívida
            </button>
          )}
        </div>
        {totals && (
          <StatRow
            stats={[
              { label: "Ainda deve", value: money(totals.balance) },
              { label: "Próximas parcelas", value: money(totals.payment), note: "somadas" },
              { label: "Juros que ainda vai pagar", value: money(totals.interest) },
            ]}
          />
        )}
        {loans.length > 0 && !totals && (
          <p className="font-medium">Tudo pago: nenhuma parcela pela frente.</p>
        )}
        {adding && <LoanForm onSaved={onChanged} onCancel={() => onAdding(false)} />}
      </section>
      <LoanOrderCard loans={loans} hidden={hidden} />
      {loans.map((loan) => (
        <LoanCard key={loan.id} loan={loan} hidden={hidden} onChanged={onChanged} />
      ))}
    </div>
  );
}

function LoanCard({
  loan,
  hidden,
  onChanged,
}: {
  loan: api.Loan;
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const [panel, setPanel] = useState<Panel | null>(null);
  const open = loan.next_payment !== null;
  const left = loan.months - loan.paid;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const period = loan.rate_period === "month" ? "ao mês" : "ao ano";
  const toggle = (next: Panel) => setPanel(panel === next ? null : next);
  const titleId = `divida-${loan.id}`;
  return (
    <section aria-labelledby={titleId} className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div>
          <h3 id={titleId} className={CARD_TITLE}>
            {loan.name}
          </h3>
          <p className="text-muted text-sm">
            {loan.method === "price" ? "Parcela fixa (Price)" : "Parcela que cai (SAC)"}
            {!hidden && ` · ${ratePct(loan.rate_pct)}% ${period}`}
          </p>
        </div>
        {open ? (
          <p className="text-sm sm:text-right">
            <span className="text-muted block">Ainda deve</span>
            <span className="font-display text-2xl font-semibold tabular-nums">
              {money(loan.balance)}
            </span>
          </p>
        ) : (
          <span className={CHIP}>✓ Terminou em {formatMonthLong(loan.last_due.slice(0, 7))}</span>
        )}
      </div>

      <div>
        <div
          role="progressbar"
          aria-label={`Parcelas pagas de ${loan.name}`}
          aria-valuemin={0}
          aria-valuemax={loan.months}
          aria-valuenow={loan.paid}
          className="bg-mist h-2 overflow-hidden rounded-full"
        >
          <div
            className="bg-brand h-full rounded-full"
            style={{ width: `${(loan.paid / loan.months) * 100}%` }}
          />
        </div>
        <p className="text-muted mt-1.5 text-sm">
          {loan.paid} de {loan.months} parcelas
          {open && ` · faltam ${duration(left)}, até ${formatMonthLong(loan.last_due.slice(0, 7))}`}
        </p>
      </div>

      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
        {open && loan.next_due && (
          <div>
            <dt className="text-muted">Próxima parcela, {formatDate(loan.next_due)}</dt>
            <dd className="font-semibold tabular-nums">{money(loan.next_payment ?? "0.00")}</dd>
          </div>
        )}
        <div>
          <dt className="text-muted">Juros já pagos</dt>
          <dd className="font-semibold tabular-nums">{money(loan.interest_paid)}</dd>
        </div>
        {open && (
          <div>
            <dt className="text-muted">Juros que faltam</dt>
            <dd className="font-semibold tabular-nums">{money(loan.interest_left)}</dd>
          </div>
        )}
      </dl>
      {loan.balance_informed && loan.balance_on && (
        <p className="text-muted text-xs">
          Conta feita a partir do saldo que você informou em {formatDate(loan.balance_on)}.
        </p>
      )}

      {hidden ? (
        <p className="text-muted text-sm">Mostre os valores para simular ou editar.</p>
      ) : (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {open && (
            <button
              type="button"
              aria-expanded={panel === "prepay"}
              onClick={() => toggle("prepay")}
              className={BTN_LINK}
            >
              Vale adiantar?
            </button>
          )}
          <button
            type="button"
            aria-expanded={panel === "table"}
            onClick={() => toggle("table")}
            className={ROW_LINK}
          >
            Ver parcelas
          </button>
          <button
            type="button"
            aria-expanded={panel === "edit"}
            onClick={() => toggle("edit")}
            className={ROW_ACTION}
          >
            Editar<span className="sr-only"> {loan.name}</span>
          </button>
        </div>
      )}
      {!hidden && panel === "prepay" && <PrepayForm loan={loan} />}
      {!hidden && panel === "table" && <InstallmentTable loan={loan} />}
      {!hidden && panel === "edit" && (
        <LoanForm current={loan} onSaved={onChanged} onCancel={() => setPanel(null)} />
      )}
    </section>
  );
}

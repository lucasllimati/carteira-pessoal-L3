"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { MoneyInput, PercentInput } from "@/components/number-input";
import { BTN_LINK, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { duration, monthsSooner, prepayOrInvest, ratePct } from "@/lib/loans";

const money = (value: string) => formatMoney(value, "BRL");
const FIRST_ROWS = 12;

/** Quanto economiza ao adiantar um valor hoje e se um investimento renderia mais. */
export function PrepayForm({ loan }: { loan: api.Loan }) {
  const [extra, setExtra] = useState("");
  const [yields, setYields] = useState("");
  const [found, setFound] = useState<{ result: api.LoanSimulation; invest: string | null } | null>(
    null,
  );
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function simulate(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(extra, 2);
    const invest = yields.trim() ? parseDecimalInput(yields, 2) : null;
    if (!value || value.startsWith("-") || Number(value) === 0) {
      setMessage(`Informe quanto quer adiantar (${DECIMAL_HINT}).`);
      return;
    }
    if (yields.trim() && invest === null) {
      setMessage("O rendimento não parece uma porcentagem (ex.: 10,5).");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      setFound({ result: await api.simulateLoan(loan.id, value), invest });
    } catch (err) {
      setFound(null);
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="bg-mist flex flex-col gap-4 rounded-xl p-4">
      <form
        onSubmit={(event) => void simulate(event)}
        noValidate
        aria-label={`Adiantar ${loan.name}`}
        className="flex flex-wrap items-end gap-4"
      >
        <label className={LABEL}>
          Adiantar hoje (R$)
          <MoneyInput
            value={extra}
            onChange={(e) => setExtra(e.target.value)}
            className={`${FIELD} max-w-40`}
          />
        </label>
        <label className={LABEL}>
          Se investisse, renderia (% ao ano, já sem imposto)
          <PercentInput
            value={yields}
            placeholder="Opcional"
            onChange={(e) => setYields(e.target.value)}
            className={`${FIELD} max-w-40`}
          />
        </label>
        <button type="submit" disabled={busy} className={BTN_SECONDARY}>
          Calcular
        </button>
        <p role="alert" className="text-loss basis-full text-sm empty:hidden">
          {message ?? ""}
        </p>
      </form>
      <div aria-live="polite">{found && <PrepayResult loan={loan} {...found} />}</div>
    </div>
  );
}

export function PrepayResult({
  loan,
  result,
  invest,
}: {
  loan: api.Loan;
  result: api.LoanSimulation;
  invest: string | null;
}) {
  const left = loan.months - loan.paid;
  const verdict = prepayOrInvest(loan.yearly_pct, invest);
  if (result.shorter.months === 0) {
    return (
      <p className="font-medium">
        Quita a dívida e deixa de pagar {money(result.shorter.interest_saved)} de juros.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="text-muted text-sm">Mantendo a parcela</p>
          <p className="font-semibold">
            Acaba {duration(monthsSooner(left, result.shorter))} antes
          </p>
          <p className="text-sm">Economiza {money(result.shorter.interest_saved)} de juros.</p>
        </div>
        <div>
          <p className="text-muted text-sm">Mantendo o prazo</p>
          <p className="font-semibold">Próxima parcela cai para {money(result.lighter.payment)}</p>
          <p className="text-sm">Economiza {money(result.lighter.interest_saved)} de juros.</p>
        </div>
      </div>
      <p className="text-sm">
        Adiantar equivale a um rendimento de <strong>{ratePct(loan.yearly_pct)}% ao ano</strong>,
        sem imposto.
        {verdict === "prepay" && " É mais do que o investimento que você informou."}
        {verdict === "invest" && " O investimento que você informou rende mais."}
        {verdict === "same" && " É o mesmo que o investimento que você informou."}
      </p>
      <p className="text-muted text-xs">
        É uma conta, não uma recomendação. Antes de adiantar, confira se a sua reserva de emergência
        continua completa.
      </p>
    </div>
  );
}

export function InstallmentTable({ loan }: { loan: api.Loan }) {
  const load = useCallback(() => api.listInstallments(loan.id), [loan.id]);
  const rows = useResource(load);
  const [all, setAll] = useState(false);
  if (rows.state.kind === "loading") {
    return (
      <div role="status" className="bg-mist h-40 animate-pulse rounded-xl">
        <span className="sr-only">Carregando as parcelas…</span>
      </div>
    );
  }
  if (rows.state.kind === "error") {
    return <LoadError message={rows.state.message} onRetry={rows.reload} />;
  }
  const left = rows.state.data.slice(loan.paid);
  const shown = all || left.length === 0 ? rows.state.data : left.slice(0, FIRST_ROWS);
  return (
    <div className="flex flex-col items-start gap-3">
      <div
        tabIndex={0}
        role="region"
        aria-label={`Parcelas de ${loan.name}`}
        className="focus-visible:outline-brand max-h-96 w-full overflow-auto rounded-lg focus-visible:outline-2"
      >
        <table className="w-full min-w-[34rem] text-sm tabular-nums">
          <caption className="sr-only">Parcelas, em reais</caption>
          <thead className="bg-surface text-muted sticky top-0 text-left text-xs">
            <tr>
              {["Parcela", "Vence em", "Valor", "Juros", "Abate da dívida", "Ainda deve"].map(
                (label, index) => (
                  <th
                    key={label}
                    scope="col"
                    className={`py-2 pr-3 font-medium ${index > 1 ? "text-right" : ""}`}
                  >
                    {label}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {shown.map((row) => (
              <tr key={row.number} className={row.number <= loan.paid ? "text-muted" : ""}>
                <th scope="row" className="py-1.5 pr-3 text-left font-normal">
                  {row.number}
                  {row.number <= loan.paid && <span aria-label="paga"> ✓</span>}
                </th>
                <td className="py-1.5 pr-3">{formatDate(row.due)}</td>
                <td className="py-1.5 pr-3 text-right font-medium">{money(row.payment)}</td>
                <td className="py-1.5 pr-3 text-right">{money(row.interest)}</td>
                <td className="py-1.5 pr-3 text-right">{money(row.principal)}</td>
                <td className="py-1.5 pr-3 text-right">{money(row.balance)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {shown.length < rows.state.data.length && (
        <button type="button" onClick={() => setAll(true)} className={BTN_LINK}>
          Ver todas as {rows.state.data.length} parcelas
        </button>
      )}
    </div>
  );
}

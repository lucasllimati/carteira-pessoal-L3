"use client";

import { useState } from "react";

import { MoneyInput, PriceInput, QuantityInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { IncomeInput, IncomeKind } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { subtractMoney } from "@/lib/decimal";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

import { FIELD, ImportedNote, LABEL, PRIMARY, toField } from "./trade-form";

export const KIND_LABEL: Record<IncomeKind, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento (FII)",
  outro: "Outro",
};

/** Por cota: valor por cota + data com, e a API calcula o total pelas cotas da carteira
 * (refeito se as compras mudarem, ADR 0023). Total: o valor que caiu na conta, fixo. */
export type Mode = "per_share" | "total";

export type Values = {
  mode: Mode;
  pay_date: string;
  ticker: string;
  kind: IncomeKind;
  amount: string;
  per_share: string;
  currency: CurrencyCode;
  ex_date: string;
  quantity: string;
  /** Imposto retido no exterior (só no total em dólar; Lei 14.754/2023, art. 4º). */
  withheld: string;
  /** Reembolso de ação alugada (só no total em reais). */
  reimbursement: boolean;
};

const isZero = (value: string) => /^0(\.0*)?$/.test(value);

export function toInput(values: Values): IncomeInput | string {
  const ticker = values.ticker.trim().toUpperCase();
  if (!ticker) return "Informe o código do ativo que pagou.";
  if (!values.pay_date) return "Informe a data em que o dinheiro entrou.";
  if (values.ex_date && values.ex_date > values.pay_date) {
    return "A data com não pode ser depois do pagamento.";
  }
  if (values.mode === "per_share") {
    const perShare = parseDecimalInput(values.per_share, 10);
    if (perShare === null || isZero(perShare)) return `Informe o valor por cota (${DECIMAL_HINT}).`;
    if (!values.ex_date) {
      return "Informe a data com: o valor é calculado pelas cotas que você tinha nela.";
    }
    return {
      pay_date: values.pay_date,
      ticker,
      kind: values.kind,
      per_share: perShare,
      currency: values.currency,
      ex_date: values.ex_date,
    };
  }
  const amount = parseDecimalInput(values.amount, 2);
  if (amount === null || isZero(amount)) return `Informe o valor recebido (${DECIMAL_HINT}).`;
  const quantity = values.quantity.trim() === "" ? null : parseDecimalInput(values.quantity, 10);
  if (quantity === null && values.quantity.trim() !== "") return "Quantidade inválida.";
  const input: IncomeInput = {
    pay_date: values.pay_date,
    ticker,
    kind: values.kind,
    amount,
    currency: values.currency,
    ex_date: values.ex_date || null,
    quantity,
  };
  if (values.currency === "BRL" && values.reimbursement) return { ...input, reimbursement: true };
  if (values.currency !== "USD" || values.withheld.trim() === "") return input;
  const withheld = parseDecimalInput(values.withheld, 2);
  if (withheld === null) return `Imposto retido inválido (${DECIMAL_HINT}).`;
  return { ...input, withheld };
}

/** O retido de um provento em dólar lançado com o bruto (o estimado não se edita). */
function savedWithheld(event: api.IncomeEventItem | null): string {
  if (!event || event.currency !== "USD" || event.source === "auto" || !event.gross_amount) {
    return "";
  }
  return toField(subtractMoney(event.gross_amount, event.amount));
}

export function initialValues(event: api.IncomeEventItem | null): Values {
  return {
    mode: event === null || event.per_share !== null ? "per_share" : "total",
    pay_date: event?.pay_date ?? todayIso(),
    ticker: event?.ticker ?? "",
    kind: event?.kind ?? "dividendo",
    amount: event ? toField(event.amount) : "",
    per_share: event?.per_share ? toField(event.per_share) : "",
    currency: event?.currency ?? "BRL",
    ex_date: event?.ex_date ?? "",
    quantity: event?.quantity ? toField(event.quantity) : "",
    withheld: savedWithheld(event),
    reimbursement: event?.reimbursement ?? false,
  };
}

/** Registro manual de provento, por cota (o total segue as cotas da carteira na data com)
 * ou pelo total que caiu na conta, ou edição de um provento salvo (`event`), manual ou do
 * extrato (o do extrato fica sempre pelo total recebido). A data com é opcional no total:
 * se for informada, a conferência de quantidade passa a olhar a posição desse dia. */
export function IncomeForm({
  event: saved = null,
  preset,
  onSaved,
}: {
  event?: api.IncomeEventItem | null;
  /** Campos já preenchidos num registro novo. */
  preset?: Partial<Values>;
  onSaved: () => Promise<void> | void;
}) {
  const [values, setValues] = useState<Values>(() => ({ ...initialValues(saved), ...preset }));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Values) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: event.target.value }));
  const imported = saved?.source === "import";
  const perShare = values.mode === "per_share" && !imported;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const input = toInput(values);
    if (typeof input === "string") {
      setError(input);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (saved) await api.updateIncome(saved.id, input);
      else await api.createIncome(input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
      {!imported && (
        <fieldset className="flex flex-col gap-2 text-sm">
          <legend className="mb-1 font-medium">Como informar o valor</legend>
          <label className="flex items-start gap-2">
            <input
              type="radio"
              name="income-mode"
              value="per_share"
              checked={values.mode === "per_share"}
              onChange={set("mode")}
              className="accent-brand mt-1"
            />
            <span>
              Por cota
              <span className="text-muted block">
                O total sai das cotas que você tinha na data com e muda sozinho se você corrigir uma
                compra ou venda.
              </span>
            </span>
          </label>
          <label className="flex items-start gap-2">
            <input
              type="radio"
              name="income-mode"
              value="total"
              checked={values.mode === "total"}
              onChange={set("mode")}
              className="accent-brand mt-1"
            />
            <span>
              Valor total recebido
              <span className="text-muted block">Fica fixo, como caiu na conta.</span>
            </span>
          </label>
        </fieldset>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Ativo
          <input
            value={values.ticker}
            onChange={set("ticker")}
            placeholder="ITSA4"
            autoCapitalize="characters"
            maxLength={12}
            className={`${FIELD} uppercase`}
          />
        </label>
        <label className={LABEL}>
          Tipo
          <select value={values.kind} onChange={set("kind")} className={FIELD}>
            {(Object.keys(KIND_LABEL) as IncomeKind[]).map((kind) => (
              <option key={kind} value={kind}>
                {KIND_LABEL[kind]}
              </option>
            ))}
          </select>
        </label>
        {perShare ? (
          <>
            <label className={LABEL}>
              Valor por cota
              <PriceInput
                perShare
                value={values.per_share}
                onChange={set("per_share")}
                placeholder="1,10"
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Data com
              <input
                type="date"
                value={values.ex_date}
                onChange={set("ex_date")}
                className={FIELD}
              />
            </label>
          </>
        ) : (
          <label className={LABEL}>
            Valor recebido
            <MoneyInput
              value={values.amount}
              onChange={set("amount")}
              placeholder="12,34"
              className={FIELD}
            />
          </label>
        )}
        <label className={LABEL}>
          Data do pagamento
          <input type="date" value={values.pay_date} onChange={set("pay_date")} className={FIELD} />
        </label>
        {!perShare && (
          <label className={LABEL}>
            Data com (opcional)
            <input
              type="date"
              value={values.ex_date}
              max={values.pay_date || undefined}
              onChange={set("ex_date")}
              aria-describedby="income-ex-date-hint"
              className={FIELD}
            />
            <span id="income-ex-date-hint" className="text-muted text-xs font-normal">
              O último dia em que quem tinha o ativo recebia. Se informar, a conferência usa as
              cotas que você tinha nesse dia, e não as do dia do pagamento.
            </span>
          </label>
        )}
        <label className={LABEL}>
          Moeda
          <select value={values.currency} onChange={set("currency")} className={FIELD}>
            <option value="BRL">Real (R$)</option>
            <option value="USD">Dólar (US$)</option>
          </select>
        </label>
      </div>
      {!perShare && values.currency === "USD" && (
        <label className={`${LABEL} sm:max-w-[50%]`}>
          Imposto retido lá fora (US$, opcional)
          <MoneyInput
            value={values.withheld}
            onChange={set("withheld")}
            placeholder="3,00"
            aria-describedby="income-withheld-hint"
            className={FIELD}
          />
          <span id="income-withheld-hint" className="text-muted text-xs font-normal">
            Está no informe da corretora. Entra no imposto do exterior: o bruto é o recebido mais o
            retido, e o retido pode abater o imposto daqui.
          </span>
        </label>
      )}
      {!perShare && values.currency === "BRL" && (
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={values.reimbursement}
            onChange={(event) =>
              setValues((current) => ({ ...current, reimbursement: event.target.checked }))
            }
            className="accent-brand mt-1"
          />
          <span>
            É reembolso de ação alugada
            <span className="text-muted block">
              Quem pagou foi quem pegou a ação emprestada. Conta na sua renda e fica fora das linhas
              do IRPF, com um aviso.
            </span>
          </span>
        </label>
      )}
      {!perShare && (
        <details className="group text-sm" open={saved !== null && values.quantity !== ""}>
          <summary className="text-brand cursor-pointer font-medium">
            Mais detalhes (opcional)
          </summary>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            <label className={LABEL}>
              Quantidade que rendeu
              <QuantityInput
                value={values.quantity}
                onChange={set("quantity")}
                placeholder="100"
                className={FIELD}
              />
            </label>
          </div>
        </details>
      )}
      {saved?.source === "import" && <ImportedNote fileName={saved.import_file_name} />}
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : saved ? "Salvar alterações" : "Registrar provento"}
      </button>
    </form>
  );
}

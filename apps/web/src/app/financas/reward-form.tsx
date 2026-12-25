"use client";

import { useState } from "react";

import { MoneyInput, QuantityInput } from "@/components/number-input";
import { BTN_DANGER, BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import * as api from "@/lib/api";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { KIND_LABEL } from "@/lib/rewards";

/** O valor da API no campo: sem os centavos zerados de ponto e milha. */
const typed = (value: string | null | undefined, cash: boolean) =>
  (cash ? (value ?? "") : (value ?? "").replace(/\.00$/, "")).replace(".", ",");

/** Cadastro de um programa: saldo, o que vence e o ano do cartão (os dois últimos opcionais). */
export function RewardForm({
  current,
  onSaved,
  onCancel,
}: {
  current?: api.Reward;
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const wasCash = current?.kind === "cashback";
  const [form, setForm] = useState({
    name: current?.name ?? "",
    kind: current?.kind ?? ("points" as api.Reward["kind"]),
    balance: typed(current?.balance, wasCash),
    expiring: typed(current?.expiring, wasCash),
    expiresOn: current?.expires_on ?? "",
    year: String(current?.result_year ?? todayIso().slice(0, 4)),
    returned: typed(current?.returned, true),
    fee: typed(current?.fee, true),
  });
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  const cash = form.kind === "cashback";
  const Amount = cash ? MoneyInput : QuantityInput;
  const unit = cash ? "R$" : form.kind === "miles" ? "milhas" : "pontos";

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    const read = (text: string, places: number) => {
      const value = parseDecimalInput(text, places);
      return value === null || value.startsWith("-") ? null : value;
    };
    const places = cash ? 2 : 0;
    const balance = read(form.balance, places);
    const expiring = form.expiring.trim() ? read(form.expiring, places) : null;
    const hasYear = Boolean(form.returned.trim() || form.fee.trim());
    const returned = form.returned.trim() ? read(form.returned, 2) : "0";
    const fee = form.fee.trim() ? read(form.fee, 2) : "0";
    if (!form.name.trim()) return setMessage("Dê um nome ao programa.");
    if (balance === null) {
      return setMessage(
        cash ? `Informe o saldo (${DECIMAL_HINT}).` : "Informe o saldo, sem casas.",
      );
    }
    if (form.expiring.trim() && expiring === null) {
      return setMessage("Quanto vence não parece um número.");
    }
    if ((expiring === null) !== (form.expiresOn === "")) {
      return setMessage("Preencha quanto vence e a data, ou deixe os dois vazios.");
    }
    if (hasYear && (returned === null || fee === null)) {
      return setMessage(`Confira quanto voltou e a anuidade (${DECIMAL_HINT}).`);
    }
    if (hasYear && !/^20\d\d$/.test(form.year)) return setMessage("Informe o ano (ex.: 2026).");
    const body: api.RewardInput = {
      name: form.name.trim(),
      kind: form.kind,
      balance,
      expiring,
      expires_on: form.expiresOn || null,
      result_year: hasYear ? Number(form.year) : null,
      returned: hasYear ? returned : null,
      fee: hasYear ? fee : null,
    };
    void run(() => (current ? api.updateReward(current.id, body) : api.createReward(body)));
  }

  return (
    <form
      onSubmit={save}
      noValidate
      aria-label={current ? `Programa ${current.name}` : "Novo programa"}
      className="bg-mist flex flex-col gap-4 rounded-xl p-4"
    >
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className={LABEL}>
          Nome do programa
          <input
            value={form.name}
            maxLength={80}
            onChange={(e) => set({ name: e.target.value })}
            placeholder="Ex.: pontos do cartão"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Tipo
          <select
            value={form.kind}
            onChange={(e) => set({ kind: e.target.value as api.Reward["kind"] })}
            className={FIELD}
          >
            {Object.entries(KIND_LABEL).map(([kind, label]) => (
              <option key={kind} value={kind}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Saldo ({unit})
          <Amount
            value={form.balance}
            onChange={(e) => set({ balance: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Quanto vence ({unit}, opcional)
          <Amount
            value={form.expiring}
            onChange={(e) => set({ expiring: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Vence em
          <input
            type="date"
            value={form.expiresOn}
            onChange={(e) => set({ expiresOn: e.target.value })}
            className={FIELD}
          />
        </label>
      </div>
      <details open={current?.result_year != null}>
        <summary className="cursor-pointer text-sm font-medium">
          O cartão paga a anuidade? (opcional)
        </summary>
        <p className="text-muted mt-2 max-w-prose text-sm">
          Some o que você ganhou no ano, em reais: cashback que caiu e o que deixou de pagar usando
          pontos ou milhas.
        </p>
        <div className="mt-3 grid gap-4 sm:grid-cols-3">
          <label className={LABEL}>
            Ano
            <input
              inputMode="numeric"
              maxLength={4}
              value={form.year}
              onChange={(e) => set({ year: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Voltou no ano (R$)
            <MoneyInput
              value={form.returned}
              onChange={(e) => set({ returned: e.target.value })}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Anuidade do ano (R$)
            <MoneyInput
              value={form.fee}
              onChange={(e) => set({ fee: e.target.value })}
              className={FIELD}
            />
          </label>
        </div>
      </details>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {message ?? ""}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {current ? "Salvar" : "Adicionar"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
        {current && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (window.confirm(`Remover "${current.name}"? Não dá para desfazer.`)) {
                void run(() => api.deleteReward(current.id));
              }
            }}
            className={`${BTN_DANGER} sm:ml-auto`}
          >
            Remover programa
          </button>
        )}
      </div>
    </form>
  );
}

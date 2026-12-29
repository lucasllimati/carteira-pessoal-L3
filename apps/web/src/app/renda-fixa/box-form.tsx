"use client";

import { useId, useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { BTN_PRIMARY, FIELD, LABEL } from "@/components/ui";
import * as api from "@/lib/api";
import type { Holding } from "@/lib/api";
import {
  type BoxDraft,
  draftOfBox,
  MAX_BOX_DESCRIPTION,
  readBalance,
  readBox,
  valueToday,
} from "@/lib/boxes";
import { KNOWN_BROKERS } from "@/lib/brokers";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";

export function useSaving(onSaved: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function save(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para salvar.");
      setBusy(false);
    }
  }
  return { busy, error, setError, save };
}

/** O depósito de partida e o saldo do dia: sem o saldo, ela já nasceria como "saldo parado". */
async function createBox(input: api.HoldingInput) {
  const { id } = await api.createHolding(input);
  const first = input.first_entry;
  // Se só o saldo falhar, a caixinha está criada e com o valor certo: tentar de novo repetiria.
  if (first) await api.addHoldingEntry(id, { ...first, kind: "balance" }).catch(() => undefined);
}

/** Cria ou edita uma caixinha, ou transforma em caixinha o que já está em Renda fixa. */
export function BoxForm({
  box,
  existing,
  start,
  onSaved,
}: {
  box: Holding | null;
  /** O que pode virar caixinha; só ao criar. */
  existing: Holding[];
  /** O que o banco já disse da nova: taxa e valor. */
  start?: Partial<BoxDraft>;
  onSaved: () => Promise<void>;
}) {
  const [from, setFrom] = useState<Holding | null>(box);
  const [draft, setDraft] = useState<BoxDraft>(() => ({ ...draftOfBox(box), ...start }));
  const banks = useId();
  const { busy, error, setError, save } = useSaving(onSaved);
  const set = (patch: Partial<BoxDraft>) => setDraft((old) => ({ ...old, ...patch }));
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const input = readBox(draft, from);
        if (typeof input === "string") return setError(input);
        void save(() => (from ? api.updateHolding(from.id, input) : createBox(input)));
      }}
    >
      {start && (
        <p className="text-muted text-sm">
          Taxa e valor vieram do banco. Tem mais de uma caixinha com esta taxa? Ponha aqui só o
          valor desta: o resto continua na lista para você criar a próxima.
        </p>
      )}
      {box === null && !start && existing.length > 0 && (
        <label className={LABEL}>
          Já está em Renda fixa?
          <select
            value={from?.id ?? ""}
            onChange={(e) => {
              const chosen = existing.find((h) => h.id === e.target.value) ?? null;
              setFrom(chosen);
              setDraft(draftOfBox(chosen));
            }}
            className={FIELD}
          >
            <option value="">Não, é nova</option>
            {existing.map((holding) => (
              <option key={holding.id} value={holding.id}>
                {holding.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:gap-5">
        <label className={LABEL}>
          Nome
          <input
            value={draft.name}
            maxLength={80}
            placeholder="Reserva, viagem, IPVA"
            onChange={(e) => set({ name: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Em que banco está
          <input
            value={draft.institution}
            maxLength={60}
            list={banks}
            placeholder="Nubank, BTG Pactual, PicPay"
            onChange={(e) => set({ institution: e.target.value })}
            className={FIELD}
          />
          <datalist id={banks}>
            {KNOWN_BROKERS.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Para que é (opcional)
          <textarea
            value={draft.description}
            maxLength={MAX_BOX_DESCRIPTION}
            rows={2}
            onChange={(e) => set({ description: e.target.value })}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Quanto do CDI ela rende (%)
          <PercentInput
            value={draft.rate}
            onChange={(e) => set({ rate: e.target.value })}
            className={FIELD}
          />
        </label>
        {from === null && (
          <label className={LABEL}>
            Quanto há nela hoje (R$)
            <MoneyInput
              value={draft.balance}
              onChange={(e) => set({ balance: e.target.value })}
              className={FIELD}
            />
          </label>
        )}
        <label className="bg-mist flex items-start gap-3 rounded-xl p-4 text-sm sm:col-span-2">
          <input
            type="checkbox"
            checked={draft.is_emergency_reserve}
            onChange={(e) => set({ is_emergency_reserve: e.target.checked })}
            className="accent-brand mt-0.5 size-4"
          />
          <span>
            <span className="font-semibold">Faz parte da reserva de emergência</span>
            <span className="text-muted mt-0.5 block">
              Fica fora do patrimônio, das metas e do plano de aporte. O rendimento aparece em
              Reserva.
            </span>
          </span>
        </label>
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className={`${BTN_PRIMARY} sm:self-start`}>
        {busy ? "Salvando…" : "Salvar caixinha"}
      </button>
    </form>
  );
}

/** O saldo de hoje e o que entrou ou saiu desde o último. */
export function BoxBalanceForm({
  box,
  amount,
  onSaved,
}: {
  box: Holding;
  /** Já preenchido: a estimativa ou o valor do banco. */
  amount: string;
  onSaved: () => Promise<void>;
}) {
  const estimate = valueToday(box);
  const [draft, setDraft] = useState({
    balance: amount.replace(".", ","),
    stored: "",
    taken: "",
  });
  const { busy, error, setError, save } = useSaving(onSaved);
  const field = (key: keyof typeof draft, label: string) => (
    <label className={LABEL}>
      {label}
      <MoneyInput
        value={draft[key]}
        onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
        className={FIELD}
      />
    </label>
  );
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const moves = readBalance(draft);
        if (typeof moves === "string") return setError(moves);
        void save(async () => {
          for (const move of moves)
            await api.addHoldingEntry(box.id, { entry_date: todayIso(), ...move });
        });
      }}
    >
      <p className="text-muted text-sm">
        Pela taxa, hoje ela teria {formatMoney(estimate, "BRL")}. Confira no app do banco e corrija
        se for diferente. Use o valor antes do imposto.
      </p>
      {field("balance", "Quanto há nela hoje (R$)")}
      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="mb-2 text-sm">
          {box.as_of ? `Desde ${formatDate(box.as_of)}, você:` : "Desde o começo, você:"}
        </legend>
        {field("stored", "Guardou (R$, opcional)")}
        {field("taken", "Tirou (R$, opcional)")}
      </fieldset>
      <p className="text-muted text-sm">
        Com isso, o que você guardou não conta como rendimento. O que já entrou pelo extrato não
        precisa repetir.
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className={BTN_PRIMARY}>
        {busy ? "Salvando…" : "Salvar saldo"}
      </button>
    </form>
  );
}

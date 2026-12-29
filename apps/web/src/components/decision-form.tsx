"use client";

import { useState } from "react";

import { Segmented } from "@/components/segmented";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import type { DecisionAction, NewDecision } from "@/lib/api";
import { todayIso } from "@/lib/forms";

const MAX = 500;
const MAX_RULE = 300;
const WAITS = [
  { value: "0", label: "Já fiz" },
  { value: "1", label: "Esperar 1 dia" },
  { value: "7", label: "Esperar 7 dias" },
  { value: "30", label: "Esperar 30 dias" },
] as const;

/** Uma decisão: o que, por que, o que faria sair e se é para esperar antes de agir. */
export function DecisionForm({
  ticker,
  options = [],
  day: startDay,
  busy,
  onSave,
  onCancel,
}: {
  /** Vazio = a pessoa escreve o código. */
  ticker: string;
  options?: readonly string[];
  day: string;
  busy: boolean;
  onSave: (body: NewDecision) => Promise<void>;
  onCancel: () => void;
}) {
  const [code, setCode] = useState(ticker);
  const [action, setAction] = useState<DecisionAction>("buy");
  const [wait, setWait] = useState<(typeof WAITS)[number]["value"]>("0");
  const [day, setDay] = useState(startDay);
  const [reason, setReason] = useState("");
  const [rule, setRule] = useState("");
  const waiting = wait !== "0" && action !== "hold";
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void onSave({
          ticker: code,
          action,
          bought_on: day,
          reason,
          exit_rule: rule.trim() || null,
          wait_days: waiting ? Number(wait) : null,
        });
      }}
      className="bg-mist flex flex-col gap-4 rounded-xl p-4"
    >
      <Segmented
        label="O que você decidiu"
        value={action}
        onChange={setAction}
        options={[
          { value: "buy", label: "Comprar" },
          { value: "sell", label: "Vender" },
          { value: "hold", label: "Manter" },
        ]}
      />
      {action !== "hold" && (
        <Segmented label="Quando" value={wait} onChange={setWait} options={WAITS} />
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {ticker === "" && (
          <label className={LABEL}>
            Ativo
            <input
              required
              list="decisao-ativos"
              maxLength={12}
              value={code}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              placeholder="Ex.: ITSA4"
              autoComplete="off"
              className={FIELD}
            />
            <datalist id="decisao-ativos">
              {options.map((option) => (
                <option key={option} value={option} />
              ))}
            </datalist>
          </label>
        )}
        {!waiting && (
          <label className={LABEL}>
            Dia
            <input
              type="date"
              required
              max={todayIso()}
              value={day}
              onChange={(event) => setDay(event.target.value)}
              className={FIELD}
            />
          </label>
        )}
      </div>
      <label className={LABEL}>
        Por quê
        <textarea
          required
          rows={3}
          maxLength={MAX}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Ex.: paga dividendos há 10 anos e estava abaixo do meu preço teto."
          className={`${FIELD} min-h-20 resize-y`}
        />
      </label>
      {action !== "sell" && (
        <label className={LABEL}>
          O que faria você vender (opcional)
          <textarea
            rows={2}
            maxLength={MAX_RULE}
            value={rule}
            onChange={(event) => setRule(event.target.value)}
            placeholder="Ex.: se cortar o dividendo por dois anos seguidos."
            className={`${FIELD} min-h-16 resize-y`}
          />
        </label>
      )}
      {waiting && (
        <p className="text-muted text-sm">
          No fim da espera o app pergunta se você ainda quer. Ele não compra nem vende nada.
        </p>
      )}
      <div className="flex flex-wrap gap-3">
        <button
          type="submit"
          disabled={busy || !reason.trim() || !code.trim() || !day}
          className={BTN_PRIMARY}
        >
          Salvar
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}

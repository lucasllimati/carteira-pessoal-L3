"use client";

import { useState } from "react";

import { BrokerSelect } from "@/components/broker-select";
import { MoneyInput } from "@/components/number-input";
import { Segmented } from "@/components/segmented";
import { BTN_PRIMARY, FIELD, LABEL, NOTICE } from "@/components/ui";
import type { Conversion, ConversionInput } from "@/lib/api";
import { preview, rateText } from "@/lib/dollar-account";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

const typed = (value: string | undefined) => (value ?? "").replace(".", ",");
const money = (text: string) => parseDecimalInput(text, 2);
/** IOF e taxa em branco são zero. */
const cost = (text: string) => (text.trim() === "" ? "0" : money(text));

/** O comprovante da corretora: o que saiu, o que chegou e o que ficou no caminho. */
export function ConversionForm({
  saved,
  onSave,
}: {
  saved: Conversion | null;
  onSave: (body: ConversionInput) => Promise<void>;
}) {
  const [side, setSide] = useState(saved?.side ?? "buy");
  const [day, setDay] = useState(saved?.converted_on ?? todayIso());
  const [brl, setBrl] = useState(typed(saved?.brl));
  const [usd, setUsd] = useState(typed(saved?.usd));
  const [iof, setIof] = useState(typed(saved?.iof));
  const [fee, setFee] = useState(typed(saved?.fee));
  const [broker, setBroker] = useState(saved?.institution ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const buying = side === "buy";
  const seen = preview({ side, brl: money(brl), usd: money(usd), iof: cost(iof), fee: cost(fee) });

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const [reais, dollars, tax, charge] = [money(brl), money(usd), cost(iof), cost(fee)];
    if (!reais || !dollars || tax === null || charge === null) {
      setError(`Confira os valores: ${DECIMAL_HINT}.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSave({
        converted_on: day,
        side,
        brl: reais,
        usd: dollars,
        iof: tax,
        fee: charge,
        institution: broker.trim() || null,
      });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível salvar.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
      <Segmented
        label="O que você fez"
        value={side}
        onChange={setSide}
        options={[
          { value: "buy", label: "Comprei dólar" },
          { value: "sell", label: "Trouxe de volta" },
        ]}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Data
          <input
            type="date"
            required
            value={day}
            max={todayIso()}
            onChange={(event) => setDay(event.target.value)}
            className={FIELD}
          />
        </label>
        <BrokerSelect label="Corretora" empty="Não informar" value={broker} onChange={setBroker} />
        <label className={LABEL}>
          {buying ? "Saiu do banco (R$)" : "Chegou no banco (R$)"}
          <MoneyInput
            required
            value={brl}
            onChange={(event) => setBrl(event.target.value)}
            placeholder="5.600,00"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          {buying ? "Chegou na corretora (US$)" : "Saiu da corretora (US$)"}
          <MoneyInput
            required
            value={usd}
            onChange={(event) => setUsd(event.target.value)}
            placeholder="1.000,00"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          IOF (R$)
          <MoneyInput
            value={iof}
            onChange={(event) => setIof(event.target.value)}
            placeholder="0,00"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Taxa da corretora (R$)
          <MoneyInput
            value={fee}
            onChange={(event) => setFee(event.target.value)}
            placeholder="0,00"
            className={FIELD}
          />
        </label>
      </div>
      <p className="text-muted text-sm">
        {buying
          ? "O valor que saiu do banco já inclui o IOF e a taxa. Os dois estão no comprovante."
          : "O valor que chegou já vem sem o IOF e a taxa. Os dois estão no comprovante."}
      </p>
      {seen && (
        <p role="status" className={NOTICE}>
          Cada dólar {buying ? "custou" : "rendeu"} <strong>{rateText(seen.paid)}</strong> com tudo
          incluído ({rateText(seen.quoted)} sem IOF e taxa).
        </p>
      )}
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className={`${BTN_PRIMARY} self-start`}>
        {busy ? "Salvando…" : "Salvar"}
      </button>
    </form>
  );
}

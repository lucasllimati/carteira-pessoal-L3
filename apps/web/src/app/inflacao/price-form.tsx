"use client";

import { useState } from "react";

import { MoneyInput, QuantityInput } from "@/components/number-input";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL } from "@/components/ui";
import * as api from "@/lib/api";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

/** Anota o preço de um produto da cesta; no que já existe, só o preço e a data mudam. */
export function PriceForm({
  item,
  onSaved,
  onCancel,
}: {
  item?: api.BasketItem;
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(item?.name ?? "");
  const [price, setPrice] = useState("");
  const [quantity, setQuantity] = useState(item?.quantity.replace(".", ",") ?? "1");
  const [day, setDay] = useState(todayIso());
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(price, 2);
    const amount = parseDecimalInput(quantity, 3);
    if (!name.trim()) return setError("Escreva o nome do produto.");
    if (value === null || Number(value) === 0)
      return setError(`Informe o preço (${DECIMAL_HINT}).`);
    if (amount === null || Number(amount) === 0)
      return setError("Informe quanto você compra por mês.");
    if (!day) return setError("Informe a data do preço.");
    setBusy(true);
    setError("");
    try {
      await api.saveBasketPrice({
        item: name.trim(),
        on_date: day,
        price: value,
        quantity: amount,
      });
      await onSaved();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível salvar.");
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      noValidate
      aria-label={item ? `Anotar preço de ${item.name}` : "Novo produto da cesta"}
      className="bg-mist grid gap-4 rounded-xl p-4 sm:grid-cols-2 lg:grid-cols-4"
    >
      <label className={LABEL}>
        Produto
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          readOnly={item !== undefined}
          maxLength={60}
          autoComplete="off"
          placeholder="Arroz 5 kg"
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Preço (R$)
        <MoneyInput
          value={price}
          onChange={(event) => setPrice(event.target.value)}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Quanto compra por mês
        <QuantityInput
          value={quantity}
          onChange={(event) => setQuantity(event.target.value)}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        Data
        <input
          type="date"
          value={day}
          max={todayIso()}
          onChange={(event) => setDay(event.target.value)}
          className={FIELD}
        />
      </label>
      <p role="alert" className="text-loss text-sm empty:hidden sm:col-span-full">
        {error}
      </p>
      <div className="flex flex-wrap gap-3 sm:col-span-full">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Salvando…" : "Salvar preço"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Cancelar
        </button>
      </div>
    </form>
  );
}

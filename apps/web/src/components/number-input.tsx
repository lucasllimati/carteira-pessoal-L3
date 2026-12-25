"use client";

import { useLayoutEffect, useRef, useState, type ComponentPropsWithRef } from "react";

import { editNumber, groupNumber, maskNumber, type MaskOptions } from "@/lib/number-mask";

/**
 * Campo numérico com pontuação automática: milhar enquanto digita e, em dinheiro, os
 * centavos completos ao sair ("1500" → "1.500,00"). `value` e o `onChange` trabalham com
 * o texto simples ("1500"), pronto para o `parseDecimalInput`. Ao entrar no campo o valor
 * fica selecionado, para trocar sem apagar.
 *
 * Use um destes: `MoneyInput` (total, 2 casas), `PriceInput` (preço por unidade, até 8),
 * `QuantityInput` (até 10) ou `PercentInput`.
 */
type NumberInputProps = Omit<
  ComponentPropsWithRef<"input">,
  "value" | "defaultValue" | "onChange" | "inputMode" | "ref"
> & {
  value: string;
  onChange: (event: { target: { value: string } }) => void;
};

function NumberInput({
  value,
  onChange,
  options,
  onFocus,
  onBlur,
  onClick,
  ...props
}: NumberInputProps & { options: MaskOptions }) {
  const input = useRef<HTMLInputElement>(null);
  const caret = useRef<number | null>(null);
  const entered = useRef(false);
  const [editing, setEditing] = useState(false);
  // Muda a cada tecla: mesmo sem mudar o valor (apagar um ponto), o cursor volta ao lugar.
  const [, setTick] = useState(0);
  const shown = editing ? groupNumber(value) : maskNumber(value, options.fill);

  useLayoutEffect(() => {
    if (caret.current === null) return;
    input.current?.setSelectionRange(caret.current, caret.current);
    caret.current = null;
  });

  return (
    <input
      {...props}
      ref={input}
      inputMode={options.negative ? "text" : "decimal"}
      autoComplete={props.autoComplete ?? "off"}
      value={shown}
      onFocus={(event) => {
        entered.current = true;
        event.currentTarget.select();
        onFocus?.(event);
      }}
      onClick={(event) => {
        // O clique que dá o foco desfaz a seleção em alguns navegadores: refaz uma vez.
        const field = event.currentTarget;
        if (entered.current && field.selectionStart === field.selectionEnd) field.select();
        entered.current = false;
        onClick?.(event);
      }}
      onBlur={(event) => {
        entered.current = false;
        setEditing(false);
        onBlur?.(event);
      }}
      onChange={(event) => {
        const text = event.target.value;
        const next = editNumber(shown, text, event.target.selectionStart ?? text.length, options);
        entered.current = false;
        caret.current = next.caret;
        setEditing(true);
        setTick((n) => n + 1);
        if (next.raw !== value) onChange({ target: { value: next.raw } });
      }}
    />
  );
}

const MONEY: MaskOptions = { decimals: 2, fill: 2 };
const SIGNED_MONEY: MaskOptions = { ...MONEY, negative: true };
const PRICE: MaskOptions = { decimals: 8, fill: 2 };
const PER_SHARE: MaskOptions = { decimals: 10, fill: 2 };
const QUANTITY: MaskOptions = { decimals: 10, fill: 0 };
const PERCENT: MaskOptions = { decimals: 4, fill: 0 };
const SIGNED_PERCENT: MaskOptions = { ...PERCENT, negative: true };

type Signed = { allowNegative?: boolean };

/** Total em dinheiro: "1.500,00". `allowNegative` só para saldo que pode ser dívida. */
export function MoneyInput({ allowNegative = false, ...props }: NumberInputProps & Signed) {
  return <NumberInput {...props} options={allowNegative ? SIGNED_MONEY : MONEY} />;
}

/** Preço por unidade: pelo menos 2 casas, até 8 ("0,12345678"); por cota, até 10. */
export function PriceInput({
  perShare = false,
  ...props
}: NumberInputProps & { perShare?: boolean }) {
  return <NumberInput {...props} options={perShare ? PER_SHARE : PRICE} />;
}

/** Quantidade: milhar automático, sem completar casas ("1.500" ou "0,125"). */
export function QuantityInput(props: NumberInputProps) {
  return <NumberInput {...props} options={QUANTITY} />;
}

/** Percentual ou taxa: "12,5". */
export function PercentInput({ allowNegative = false, ...props }: NumberInputProps & Signed) {
  return <NumberInput {...props} options={allowNegative ? SIGNED_PERCENT : PERCENT} />;
}

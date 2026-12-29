"use client";

import { useId } from "react";

import { FIELD, LABEL, NOTICE } from "@/components/ui";
import type { FinanceAccount } from "@/lib/api";
import { type Draft, OWN_MONEY, type Purpose } from "@/lib/entry-editor";
import type { FinanceCategory } from "@/lib/finance";

type Option = { value: Purpose; title: string; text: string };

const OUT: Option[] = [
  { value: "mine", title: "Gasto meu", text: "Conta no mês, na categoria que você escolher." },
  {
    value: "people",
    title: "Paguei por alguém ou dividi",
    text: "Diga quem te deve. Só a sua parte conta.",
  },
  {
    value: "owed",
    title: "Paguei o que eu devia",
    text: "Alguém comprou para mim e eu devolvi o dinheiro.",
  },
  {
    value: "moved",
    title: "Foi para outra conta minha",
    text: "Guardei, investi ou transferi. Não é gasto.",
  },
  { value: "card", title: "Paguei a fatura do cartão", text: "As compras já contam como gasto." },
];
const IN: Option[] = [
  { value: "mine", title: "Renda minha", text: "Salário, rendimento, provento ou venda." },
  {
    value: "refund",
    title: "Devolução ou acerto",
    text: "Reembolso, estorno ou alguém que te devia pagou.",
  },
  {
    value: "moved",
    title: "Veio de outra conta minha",
    text: "Saque da corretora, resgate, transferência ou dinheiro emprestado. Não é renda nova.",
  },
];
const CARD_IN: Option[] = [
  { value: "mine", title: "Estorno ou crédito", text: "Diminui o gasto da categoria." },
  { value: "refund", title: "Devolução de uma compra", text: "Ligue à compra que voltou." },
  { value: "moved", title: "Pagamento da fatura", text: "Diga de que conta saiu." },
];

/** O que cabe escolher: do cartão não sai dinheiro para outra conta. */
export function purposesFor(direction: "in" | "out", isCard: boolean): Option[] {
  if (direction === "in") return isCard ? CARD_IN : IN;
  return isCard ? OUT.filter((o) => ["mine", "people", "owed"].includes(o.value)) : OUT;
}

/** A primeira pergunta do lançamento: a resposta decide o que a janela mostra. */
export function PurposeField({
  options,
  value,
  onChange,
}: {
  options: Option[];
  value: Purpose;
  onChange: (value: Purpose) => void;
}) {
  const name = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 font-semibold">O que é este dinheiro?</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {options.map((option) => (
          <label
            key={option.value}
            className={`has-focus-visible:outline-brand flex min-h-11 cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm has-focus-visible:outline-2 ${
              option.value === value ? "border-brand bg-mist" : "border-line hover:bg-mist"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={option.value === value}
              onChange={() => onChange(option.value)}
              className="accent-brand mt-0.5 size-4 shrink-0"
            />
            <span className="min-w-0">
              <span className="block font-semibold">{option.title}</span>
              <span className="text-muted block">{option.text}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** A outra ponta do dinheiro que só mudou de lugar, ou o cartão da fatura paga. */
export function MoveField({
  draft,
  accounts,
  neutral,
  set,
}: {
  draft: Draft;
  /** Da mesma moeda, sem a do próprio lançamento. */
  accounts: FinanceAccount[];
  neutral: FinanceCategory[];
  set: (patch: Partial<Draft>) => void;
}) {
  const key = useId();
  const out = draft.direction === "out";
  const card = draft.purpose === "card";
  const options = accounts.filter((a) =>
    card ? a.kind === "credit_card" : a.kind !== "credit_card",
  );
  const value = draft.move_to ? `account:${draft.move_to}` : draft.category_id;
  return (
    <div className="flex flex-col gap-2 text-sm">
      <label className={LABEL}>
        {card ? "Qual cartão?" : out ? "Para onde foi?" : "De onde veio?"}
        <select
          value={value}
          onChange={(e) => {
            const [kind, id] = e.target.value.split("account:");
            set(
              id === undefined
                ? { move_to: "", category_id: kind, subcategory_id: "" }
                : { move_to: id, category_id: "", subcategory_id: "" },
            );
          }}
          aria-describedby={`${key}-ajuda`}
          className={FIELD}
        >
          <option value="">Escolha</option>
          {options.length > 0 && (
            <optgroup label={card ? "Cartões" : "Suas contas"}>
              {options.map((a) => (
                <option key={a.id} value={`account:${a.id}`}>
                  {a.name}
                </option>
              ))}
            </optgroup>
          )}
          {!card && (
            <optgroup label="Sem ligar a uma conta">
              {neutral.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
              <option value={OWN_MONEY}>Caixinha, investimento ou conta fora do app</option>
            </optgroup>
          )}
        </select>
      </label>
      <p id={`${key}-ajuda`} className={NOTICE}>
        {card
          ? options.length === 0
            ? "Nenhum cartão cadastrado nesta moeda. Sem as compras do cartão no app, deixe como gasto seu: é ele que conta."
            : "Escolha isto só se as compras desse cartão estão no app. Se não estão, deixe como gasto seu, e separe dali a compra que quiser."
          : draft.move_to
            ? "Se o outro lado já veio no extrato, os dois são ligados. Se não veio, ele é criado ao salvar."
            : out
              ? "O dinheiro continua seu: não entra nos gastos do mês."
              : "O dinheiro já era seu. O rendimento conta quando cai lá, não quando você saca."}
      </p>
    </div>
  );
}

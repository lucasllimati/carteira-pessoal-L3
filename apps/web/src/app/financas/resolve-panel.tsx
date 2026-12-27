"use client";

import { useEffect, useId, useRef, useState } from "react";

import { Segmented } from "@/components/segmented";
import { BTN_PRIMARY, BTN_SECONDARY, FIELD, LABEL, NOTICE, ROW_ACTION } from "@/components/ui";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { leftOf } from "@/lib/reconcile";

import { MatchPicker } from "./match-picker";
import { EntryTitle } from "./entry-title";
import { ShareForm } from "./share-form";

/** Roda a ação e relê a tela; `true` quando deu certo. */
export type Run = (action: () => Promise<unknown>) => Promise<boolean>;

type Answer = "category" | "back" | "shared" | "own";
type Choice = { value: Answer; title: string; hint: string };

/** As respostas possíveis, nas palavras de quem usa. No cartão, o que entra é estorno. */
export function choicesFor(out: boolean, isCard: boolean): Choice[] {
  if (out) {
    const own: Choice = {
      value: "own",
      title: "Continua sendo meu",
      hint: "Guardei na caixinha, investi ou passei para outra conta minha.",
    };
    return [
      { value: "category", title: "É gasto meu", hint: "Mercado, aluguel, contas, lazer." },
      {
        value: "shared",
        title: "Paguei por outra pessoa",
        hint: "Só uma parte é minha, ou nada. Vão me devolver ou já devolveram.",
      },
      ...(isCard ? [] : [own]),
    ];
  }
  const back: Choice = {
    value: "back",
    title: "Estão me devolvendo",
    hint: "Paguei uma conta e a pessoa mandou a parte dela.",
  };
  if (isCard)
    return [
      { value: "category", title: "É estorno", hint: "A loja devolveu: o gasto diminui." },
      back,
    ];
  return [
    { value: "category", title: "É renda", hint: "Salário, lucro, venda, rendimento." },
    back,
    {
      value: "own",
      title: "Já era meu",
      hint: "Voltou da caixinha ou veio de outra conta minha.",
    },
  ];
}

/** "O que é este dinheiro?": uma transação, uma pergunta. */
export function ResolvePanel({
  item,
  account,
  accounts,
  categories,
  pair,
  suggestion,
  guess,
  links,
  hidden,
  busy,
  onAnswer,
  onRename,
}: {
  item: api.FinanceTransaction;
  account: api.FinanceAccount | undefined;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  /** O outro lado de uma transferência entre contas, se parece uma. */
  pair: api.FinanceTransaction | null;
  suggestion: api.FinanceTransaction | null;
  /** A categoria que parece ser: já vem escolhida. */
  guess: api.CategoryGuess | null;
  /** Os reembolsos já ligados a este lançamento. */
  links: api.Reimbursement[];
  hidden: boolean;
  busy: boolean;
  onAnswer: Run;
  /** Grava o nome sem passar para a próxima da fila. */
  onRename: Run;
}) {
  const key = useId();
  const heading = useRef<HTMLParagraphElement>(null);
  const out = item.amount.startsWith("-");
  const isCard = account?.kind === "credit_card";
  const [answer, setAnswer] = useState<Answer | null>(
    item.own_share !== null ? "shared" : guess && !suggestion ? "category" : null,
  );
  const { name, how } = entryOf(item);
  const money = (value: string) => formatMoney(value, item.currency, hidden);
  // Na fila, cada transação nova leva o foco (e o leitor de tela) para o começo dela.
  useEffect(() => heading.current?.focus(), []);

  if (item.transfer_id)
    return (
      <div className="flex flex-col items-start gap-4">
        <p className="text-sm">
          “{name}” está marcada como transferência entre suas contas: não conta como renda nem
          gasto.
        </p>
        <button
          type="button"
          disabled={busy}
          onClick={() => void onAnswer(() => api.unlinkTransfer(item.transfer_id ?? ""))}
          className={BTN_SECONDARY}
        >
          Não é transferência
        </button>
      </div>
    );

  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p ref={heading} tabIndex={-1} className="font-semibold break-words outline-none">
            {name}
          </p>
          <p className="text-muted text-sm">
            {[how, formatDate(item.posted_on), account?.name].filter(Boolean).join(" · ")}
          </p>
        </div>
        <p className={`shrink-0 text-lg font-semibold tabular-nums ${out ? "" : "text-gain"}`}>
          <SignedMoney item={item} hidden={hidden} />
        </p>
      </div>
      {name !== item.description && (
        <details className="-mt-4 text-sm">
          <summary className="text-muted focus-visible:outline-brand w-fit cursor-pointer py-1 focus-visible:outline-2">
            Texto do extrato
          </summary>
          <p className="break-words">{item.description}</p>
        </details>
      )}

      <EntryTitle item={item} busy={busy} save={onRename} />

      {links.length > 0 && (
        <ul className="flex flex-col gap-2 text-sm">
          {links.map((link) => {
            const other = entryOf(out ? link.income : link.expense).name;
            return (
              <li
                key={link.id}
                className={`${NOTICE} flex flex-wrap items-center justify-between gap-2`}
              >
                <span className="min-w-0 break-words">
                  {out ? "Devolvido por" : "Devolve"} <strong>{other}</strong>: {money(link.amount)}
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onAnswer(() => api.unlinkReimbursement(link.id))}
                  className={ROW_ACTION}
                >
                  Desfazer
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {pair ? (
        <Guess
          text={`O mesmo valor ${out ? "entrou" : "saiu"} em ${
            accounts.find((a) => a.id === pair.account_id)?.name ?? "outra conta"
          } em ${formatDate(pair.posted_on)}. É uma transferência entre suas contas?`}
          yes="Sim, é transferência"
          busy={busy}
          onYes={() =>
            void onAnswer(() =>
              out ? api.linkTransfer(item.id, pair.id) : api.linkTransfer(pair.id, item.id),
            )
          }
        />
      ) : (
        suggestion && (
          <Guess
            text={`Parece a devolução de “${entryOf(suggestion).name}”, que você pagou em ${formatDate(suggestion.posted_on)} (${money(suggestion.amount.replace("-", ""))}).`}
            yes="Sim, é isso"
            busy={busy}
            onYes={() => void onAnswer(() => api.linkReimbursement(suggestion.id, item.id, null))}
          />
        )
      )}

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 font-semibold">
          {out ? "Para onde foi este dinheiro?" : "De onde veio este dinheiro?"}
        </legend>
        {choicesFor(out, isCard).map((choice) => (
          <div
            key={choice.value}
            className={`rounded-xl border ${answer === choice.value ? "border-brand" : "border-line"}`}
          >
            <label className="has-focus-visible:outline-brand flex min-h-11 cursor-pointer items-start gap-3 rounded-xl p-3 has-focus-visible:outline-2">
              <input
                type="radio"
                name={`${key}-resposta`}
                checked={answer === choice.value}
                onChange={() => setAnswer(choice.value)}
                className="accent-brand mt-1 size-4 shrink-0"
              />
              <span className="min-w-0">
                <span className="block font-medium">{choice.title}</span>
                <span className="text-muted block text-sm">{choice.hint}</span>
              </span>
            </label>
            {answer === choice.value && (
              <div className="flex flex-col gap-4 p-3 pt-0">
                {choice.value === "category" && (
                  <CategoryAnswer
                    item={item}
                    asExpense={out || isCard}
                    guess={guess}
                    categories={categories}
                    busy={busy}
                    onAnswer={onAnswer}
                  />
                )}
                {choice.value === "back" && (
                  <MatchPicker
                    item={item}
                    accounts={accounts}
                    categories={categories}
                    hidden={hidden}
                    busy={busy}
                    onAnswer={onAnswer}
                  />
                )}
                {choice.value === "shared" && (
                  <SharedAnswer
                    item={item}
                    accounts={accounts}
                    categories={categories}
                    hidden={hidden}
                    busy={busy}
                    onAnswer={onAnswer}
                  />
                )}
                {choice.value === "own" && (
                  <>
                    <p className="text-sm">
                      Fica fora da renda e dos gastos. O saldo da conta não muda.
                    </p>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onAnswer(() => api.markOwnMoney(item.id))}
                      className={`${BTN_PRIMARY} self-start`}
                    >
                      Confirmar
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
        ))}
      </fieldset>
    </div>
  );
}

export function SignedMoney({
  item,
  hidden,
}: {
  item: Pick<api.FinanceTransaction, "amount" | "currency">;
  hidden: boolean;
}) {
  const out = item.amount.startsWith("-");
  return (
    <>
      {!hidden && <span aria-hidden="true">{out ? "− " : "+ "}</span>}
      {formatMoney(item.amount.replace("-", ""), item.currency, hidden)}
      <span className="sr-only">{out ? " (saída)" : " (entrada)"}</span>
    </>
  );
}

function Guess({
  text,
  yes,
  busy,
  onYes,
}: {
  text: string;
  yes: string;
  busy: boolean;
  onYes: () => void;
}) {
  return (
    <div className="bg-mist flex flex-col items-start gap-3 rounded-xl p-4 text-sm">
      <p className="break-words">{text}</p>
      <button type="button" disabled={busy} onClick={onYes} className={BTN_PRIMARY}>
        {yes}
      </button>
    </div>
  );
}

function CategoryAnswer({
  item,
  asExpense,
  guess,
  categories,
  busy,
  onAnswer,
}: {
  item: api.FinanceTransaction;
  asExpense: boolean;
  guess: api.CategoryGuess | null;
  categories: FinanceCategory[];
  busy: boolean;
  onAnswer: Run;
}) {
  const key = useId();
  const options = categories.filter(
    // "Reembolsos" não é origem: quem devolve tem a resposta própria.
    (c) =>
      c.kind === (asExpense ? "expense" : "income") &&
      !c.neutral &&
      (asExpense || c.name !== "Reembolsos"),
  );
  const likely = item.category_id ?? guess?.category_id ?? "";
  const [category, setCategory] = useState(options.some((c) => c.id === likely) ? likely : "");
  const [similar, setSimilar] = useState(false);
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (category === "") return;
        void onAnswer(async () => {
          await api.categorizeFinanceTransaction(item.id, { category_id: category });
          if (similar) await api.createRuleFrom(item.id, category);
        });
      }}
    >
      <div>
        <label htmlFor={`${key}-categoria`} className={LABEL}>
          Categoria
        </label>
        <select
          id={`${key}-categoria`}
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className={FIELD}
        >
          <option value="" disabled>
            Escolha
          </option>
          {options.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input
          type="checkbox"
          checked={similar}
          onChange={(e) => setSimilar(e.target.checked)}
          className="accent-brand size-4 shrink-0"
        />
        Usar também nas parecidas, agora e nos próximos extratos
      </label>
      <button
        type="submit"
        disabled={busy || category === ""}
        className={`${BTN_PRIMARY} self-start`}
      >
        Salvar
      </button>
    </form>
  );
}

function SharedAnswer(props: {
  item: api.FinanceTransaction;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  busy: boolean;
  onAnswer: Run;
}) {
  const { item, hidden, busy, onAnswer } = props;
  const [step, setStep] = useState<"owe" | "paid">("owe");
  return (
    <>
      <Segmented
        label="Já devolveram?"
        value={step}
        onChange={setStep}
        options={[
          { value: "owe", label: "Ainda vão devolver" },
          { value: "paid", label: "Já devolveram" },
        ]}
      />
      {step === "owe" ? (
        <ShareForm
          item={item}
          hidden={hidden}
          busy={busy}
          onSave={(own, reminder) =>
            void onAnswer(async () => {
              await api.shareExpense(item.id, own);
              if (reminder)
                await api.createReceivable(
                  { ...reminder, note: null, amount: null, monthly: false },
                  item.id,
                );
            })
          }
        />
      ) : leftOf(item) === "0.00" ? (
        <p className="text-sm">Já devolveram este gasto inteiro.</p>
      ) : (
        <MatchPicker {...props} />
      )}
    </>
  );
}

"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import { MoneyInput } from "@/components/number-input";
import { Segmented } from "@/components/segmented";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  FIELD,
  LABEL,
  NOTICE,
  ROW_LINK,
  ROW_QUIET,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { daysOf, invoiceMonth, type InvoiceShift, shiftOf } from "@/lib/card-invoice";
import {
  type Draft,
  draftName,
  draftOf,
  installmentValues,
  newDraft,
  OWN_MONEY,
  readDraft,
  sumsOf,
  withPurpose,
} from "@/lib/entry-editor";
import { entryName, entryOf } from "@/lib/entry-name";
import { withPhrase } from "@/lib/entry-phrase";
import { type FinanceCategory, shiftMonth } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";
import { RECEIPT_ACCEPT, receiptError } from "@/lib/receipts";

import { CardDebt } from "./card-debt";
import { EntryChanges } from "./entry-changes";
import { DebtsSection } from "./entry-debts";
import { RelatedPeople, ReminderFields } from "./entry-reminder";
import { LinksSection } from "./entry-links";
import { EntryPhraseField } from "./entry-phrase";
import { MoveField, PurposeField, purposesFor } from "./entry-purpose";
import { PartsSection, PeopleSection } from "./entry-split";
import { InvoiceField } from "./invoice-field";
import { PaidBySection } from "./paid-by-section";
import { SignedMoney } from "./signed-money";
import { SubcategoryField } from "./subcategory-field";
import { TransactionReceipts } from "./transaction-receipts";
import { WayOptions } from "./way-entries";

type Common = {
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  /** Como um lançamento novo começa (o valor que falta, por exemplo). */
  initial?: Partial<Draft>;
  /** Gravou ou mudou algo: relê a tela, sem fechar a janela. */
  onChanged: () => Promise<void>;
  onClose: () => void;
  /** Um Pix que paga vários gastos: abre o acerto no lugar desta janela. */
  onSettle?: (item: api.FinanceTransaction) => void;
  /** Com uma fila: "Salvar e ir para o próximo". */
  onNext?: () => void;
  /** A categoria que parece ser: já vem escolhida, e só vale ao salvar. */
  guess?: string | null;
  /** Abre já nas devoluções (vem de A receber ou de "Devoluções já ligadas"). */
  showLinks?: boolean;
};

/**
 * Criar ou editar um lançamento por inteiro, num lugar só (ADR 0043). `id` nulo: um novo, que
 * depois de salvo pode continuar aberto para ligar devoluções.
 */
export function EntryEditor({ id, ...common }: Common & { id: string | null }) {
  const [current, setCurrent] = useState(id);
  const [notice, setNotice] = useState<string | null>(null);
  /** "Salvar e lançar outro": o próximo já vem com a conta, a data e o tipo deste. */
  const [another, setAnother] = useState<{ round: number; start: Partial<Draft> } | null>(null);
  const load = useCallback(
    async () => ({
      entry: current === null ? null : await api.getEntry(current),
      subcategories: await api.listSubcategories(),
      // Só sugere: sem eles, a pessoa digita o nome.
      names: await api.getKnownPeople().catch((): string[] => []),
    }),
    [current],
  );
  const { state, reload } = useResource(load);
  // Acabou de criar: até o gravado chegar, o que está na tela é o formulário vazio.
  const waiting = state.kind === "ready" && (state.data.entry?.transaction.id ?? null) !== current;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.kind === "loading" || waiting)
    return (
      <div role="status" className="bg-mist h-72 animate-pulse rounded-xl">
        <span className="sr-only">Abrindo o lançamento…</span>
      </div>
    );
  return (
    <EntryForm
      key={current ?? `novo-${another?.round ?? 0}`}
      {...common}
      initial={another?.start ?? common.initial}
      saved={another !== null && current === null}
      entry={state.data.entry}
      subcategories={state.data.subcategories}
      names={state.data.names}
      notice={notice}
      onReload={reload}
      onCreated={(created, text) => {
        setNotice(text);
        setCurrent(created);
      }}
      onAnother={(start) => setAnother((old) => ({ round: (old?.round ?? 0) + 1, start }))}
    />
  );
}

/** Uma parte do formulário que abre e fecha; fechada, diz o que já tem. */
function Section({
  title,
  info,
  open = false,
  reach = false,
  children,
}: {
  title: string;
  info: string | null;
  open?: boolean;
  /** Abre a janela já nesta parte. */
  reach?: boolean;
  children: React.ReactNode;
}) {
  // Só o começo: depois, quem abre e fecha é a pessoa.
  const [start] = useState(open);
  const box = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (reach) box.current?.scrollIntoView({ block: "start" });
  }, [reach]);
  return (
    <details ref={box} open={start} className="border-line border-t">
      <summary className="focus-visible:outline-brand flex min-h-12 cursor-pointer items-center gap-2 py-2 text-sm focus-visible:outline-2">
        <span className="font-semibold">{title}</span>
        <span className="text-muted ml-auto min-w-0 text-right break-words">{info}</span>
      </summary>
      <div className="flex flex-col gap-3 pb-4">{children}</div>
    </details>
  );
}

export function EntryForm({
  entry,
  subcategories,
  names = [],
  accounts,
  categories,
  initial,
  notice,
  saved = false,
  onReload,
  onCreated,
  onAnother,
  onChanged,
  onClose,
  onSettle,
  onNext,
  guess = null,
  showLinks = false,
}: Common & {
  entry: api.Entry | null;
  subcategories: api.Subcategory[];
  /** Os nomes já usados, para sugerir. */
  names?: string[];
  notice: string | null;
  onReload: () => Promise<void>;
  /** Um novo foi gravado e a janela continua nele, com um recado. */
  onCreated: (id: string, notice: string) => void;
  /** O anterior acabou de ser salvo por "Salvar e lançar outro". */
  saved?: boolean;
  onAnother?: (start: Partial<Draft>) => void;
}) {
  const key = useId();
  const confirm = useConfirm();
  const item = entry?.transaction ?? null;
  const usable = accounts.filter((a) => !a.archived || a.id === item?.account_id);
  const isNeutral = (id: string) =>
    id === OWN_MONEY || categories.some((c) => c.id === id && c.neutral);
  const [opened] = useState<Draft>(() => {
    const start = entry
      ? draftOf(entry)
      : newDraft({ account_id: usable[0]?.id ?? "", posted_on: todayIso(), ...initial });
    if (isNeutral(start.category_id)) return { ...start, purpose: "moved" };
    if (showLinks) return { ...start, purpose: start.direction === "out" ? "people" : "refund" };
    return start;
  });
  const suggested = opened.category_id === "" ? guess : null;
  const [draft, setDraft] = useState<Draft>(
    suggested
      ? {
          ...opened,
          category_id: suggested,
          ...(isNeutral(suggested) ? { purpose: "moved" as const } : {}),
        }
      : opened,
  );
  const set = (patch: Partial<Draft>) => setDraft((old) => ({ ...old, ...patch }));
  const [similar, setSimilar] = useState(false);
  const [details, setDetails] = useState(false);
  const [fixRule, setFixRule] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [warranty, setWarranty] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(notice);

  const byHand = item === null || item.origin === "manual";
  const transfer = item?.transfer_id ?? null;
  const account = accounts.find((a) => a.id === draft.account_id);
  const currency = item?.currency ?? account?.currency ?? "BRL";
  const money = (value: string) => formatMoney(value, currency);
  const isCard = account?.kind === "credit_card";
  const days = isCard && account ? daysOf(account) : null;
  const [savedShift] = useState<InvoiceShift>(() => {
    const card = accounts.find((a) => a.id === item?.account_id);
    const own = card && daysOf(card);
    return item && own ? shiftOf(item.posted_on, item.invoice, own) : "0";
  });
  const [shift, setShift] = useState(savedShift);
  // Uma compra parcelada nova cria vários lançamentos: cada um cai na fatura do seu dia.
  const billed = isCard && transfer === null && (item !== null || draft.repeat === "once");
  const out = draft.direction === "out";
  const sums = sumsOf(draft);
  const linked = draft.links.length + draft.created.length;

  // No cartão, o que entra é estorno: diminui o gasto da categoria.
  const kind = out || isCard ? "expense" : "income";
  const ofKind = categories.filter((c) => c.kind === kind || c.id === draft.category_id);
  const counted = ofKind.filter((c) => !c.neutral);
  // O que volta pode ir na mesma categoria do que saiu: o resgate abate a aplicação.
  const neutral = categories.filter(
    (c) => c.neutral && (!out || c.kind === "expense" || c.id === draft.category_id),
  );
  const category = categories.find((c) => c.id === draft.category_id);
  const moving = draft.purpose === "moved" || draft.purpose === "card";
  const splits = transfer === null && !moving;
  const purposes = purposesFor(draft.direction, isCard);
  const subcategory = subcategories.find((s) => s.id === draft.subcategory_id);
  const fixed = draft.is_fixed ?? subcategory?.is_fixed ?? false;
  const rule = entry?.rule ?? null;
  // A escolha difere da regra que vale aqui: em vez de outra regra, corrige-se essa.
  const differs =
    rule !== null &&
    category !== undefined &&
    transfer === null &&
    (category.neutral
      ? // Investimento e caixinha: a regra pode ganhar também a subcategoria.
        categories.some((c) => c.id === rule.category_id && c.neutral) &&
        (rule.category_id !== category.id ||
          (draft.subcategory_id !== "" && rule.subcategory_id !== draft.subcategory_id))
      : rule.category_id !== category.id);
  const canTeach =
    !differs &&
    category !== undefined &&
    draft.category_id !== opened.category_id &&
    transfer === null;

  /** Trocar o sentido ou a conta pode deixar a categoria do tipo errado. */
  function turn(patch: Partial<Draft>) {
    const moved = { ...draft, ...patch };
    const kinds = purposesFor(
      moved.direction,
      accounts.find((a) => a.id === moved.account_id)?.kind === "credit_card",
    );
    // Mudou o sentido ou a conta: a resposta de antes pode não existir mais.
    const kept =
      patch.direction === undefined && kinds.some((option) => option.value === moved.purpose);
    const next = kept
      ? { ...moved, move_to: moved.move_to === moved.account_id ? "" : moved.move_to }
      : withPurpose(moved, "mine", moved, isNeutral);
    const card = accounts.find((a) => a.id === next.account_id)?.kind === "credit_card";
    const wanted = next.direction === "out" || card ? "expense" : "income";
    const fits =
      next.category_id === OWN_MONEY
        ? !card
        : categories.some((c) => c.id === next.category_id && c.kind === wanted);
    setDraft(fits ? next : { ...next, category_id: "", subcategory_id: "", parts: [] });
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  function save(then: "close" | "next" | "stay" | "another") {
    const ready = readDraft(draft, item ? { item, draft: opened } : null);
    if (typeof ready === "string") return setError(ready);
    const problem = file && receiptError(file);
    if (problem) return setError(problem);
    if (warranty && warranty < draft.posted_on)
      return setError("A garantia não pode acabar antes da compra.");
    void run(async () => {
      let id = item?.id ?? "";
      if (item) await api.updateEntry(item.id, ready.body);
      else ({ id } = await api.createEntry({ ...ready.body, repeat: ready.repeat }));
      try {
        if (billed && days && (shift !== "0" || savedShift !== "0"))
          await api.setTransactionInvoice(
            id,
            shift === "0" ? null : shiftMonth(invoiceMonth(draft.posted_on, days), Number(shift)),
          );
        if (draft.move_to) await api.moveToAccount(id, draft.move_to);
        else if (draft.category_id === OWN_MONEY) await api.markOwnMoney(id);
        if (similar && canTeach) await api.createRuleFrom(id, draft.category_id, details);
        if (fixRule && differs)
          await api.updateFinanceRule(rule.id, {
            ...rule,
            category_id: draft.category_id,
            subcategory_id: draft.subcategory_id || null,
          });
        if (file) await api.addReceipt(id, file);
        // Por último: repetir o "Salvar" depois de uma falha não cria a garantia duas vezes.
        if (warranty)
          await api.createWarranty({
            name: draftName(draft, item).slice(0, 80),
            bought_on: draft.posted_on,
            ends_on: warranty,
          });
      } catch (err) {
        const why = err instanceof Error ? err.message : "Não deu certo.";
        const text = `O lançamento foi salvo, mas faltou uma parte: ${why}`;
        await onChanged();
        if (item) setError(text);
        else onCreated(id, text);
        return;
      }
      await onChanged();
      if (then === "stay") onCreated(id, "");
      else if (then === "another" && onAnother)
        onAnother({
          direction: draft.direction,
          account_id: draft.account_id,
          posted_on: draft.posted_on,
        });
      else if (then === "next" && onNext) onNext();
      else onClose();
    });
  }

  const parcel = draft.repeat === "installments" && sums !== null;
  const links = (
    <LinksSection
      id={item?.id ?? null}
      draft={draft}
      saved={opened.links}
      set={set}
      money={money}
      accounts={usable.filter((a) => a.currency === currency)}
      categories={categories}
      subcategories={subcategories}
      brl={currency === "BRL"}
      onSubcategories={onReload}
      onSaveFirst={busy ? undefined : () => save("stay")}
      onSettle={
        item && item.currency === "BRL" && onSettle && transfer === null
          ? () => onSettle(item)
          : undefined
      }
    />
  );
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        save(onNext ? "next" : "close");
      }}
    >
      {item && !byHand && (
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 text-sm">
            <p className="text-lg font-semibold break-words">{entryName(item.description).name}</p>
            <p className="text-muted">
              {formatDate(item.posted_on)}
              {account && ` · ${account.name}`}
            </p>
            {entryName(item.description).name !== item.description && (
              <p className="text-muted break-words">{item.description}</p>
            )}
          </div>
          <p
            className={`shrink-0 text-xl font-semibold tabular-nums sm:text-2xl ${out ? "" : "text-gain"}`}
          >
            <SignedMoney item={item} hidden={false} />
          </p>
        </div>
      )}
      {item?.installment && (
        <p className={NOTICE}>
          Parcela {item.installment.number} de {item.installment.total}
        </p>
      )}
      {transfer && (
        <div className={`${NOTICE} flex flex-wrap items-center justify-between gap-2`}>
          <p className="min-w-0 flex-1 basis-56">
            Transferência entre suas contas: não conta como renda nem gasto.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await api.unlinkTransfer(transfer);
                await Promise.all([onChanged(), onReload()]);
              })
            }
            className={ROW_LINK}
          >
            Não é transferência
          </button>
        </div>
      )}

      {entry?.payment && (
        <p className={NOTICE}>
          Separada de <strong className="font-semibold">{entryOf(entry.payment).name}</strong>, de{" "}
          {formatDate(entry.payment.posted_on)}: aquele pagamento já não conta esta compra. Se você
          excluir esta, ele volta a contar inteiro.
        </p>
      )}

      {item === null && (
        <EntryPhraseField
          accountName={(id) => accounts.find((a) => a.id === id)?.name ?? "outra conta"}
          onRead={(read) => {
            setDraft((old) => withPhrase(old, read, usable, categories));
            setError(null);
          }}
        />
      )}

      {/* No computador, duas colunas: o que é, e com quem e com o que se liga. */}
      <div className="grid items-start gap-x-10 gap-y-4 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-4">
          {byHand && (
            <>
              <Segmented
                label="Tipo"
                value={draft.direction}
                onChange={(direction) => turn({ direction })}
                options={[
                  { value: "out", label: "Saída" },
                  { value: "in", label: "Entrada" },
                ]}
              />
              <div className="grid gap-4 sm:grid-cols-3">
                <label className={LABEL}>
                  {draft.repeat === "installments" ? "Valor total da compra" : "Valor"}
                  <MoneyInput
                    value={draft.amount}
                    onChange={(e) => set({ amount: e.target.value })}
                    placeholder="49,90"
                    className={FIELD}
                  />
                </label>
                <label className={LABEL}>
                  Data
                  <input
                    type="date"
                    value={draft.posted_on}
                    onChange={(e) => set({ posted_on: e.target.value })}
                    className={FIELD}
                  />
                </label>
                <label className={LABEL}>
                  Conta ou cartão
                  <select
                    value={draft.account_id}
                    onChange={(e) => turn({ account_id: e.target.value })}
                    className={FIELD}
                  >
                    {usable.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </>
          )}

          {billed && days && (
            <InvoiceField posted={draft.posted_on} days={days} value={shift} onChange={setShift} />
          )}

          <label className={LABEL}>
            {byHand ? "O que foi" : "Seu nome para este lançamento (opcional)"}
            <input
              value={draft.name}
              maxLength={80}
              onChange={(e) => set({ name: e.target.value })}
              placeholder={byHand ? "Mercado do bairro" : "Ex.: aspirador de pó"}
              className={FIELD}
            />
          </label>

          {splits && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={LABEL}>
                Categoria
                <select
                  value={draft.category_id}
                  onChange={(e) => {
                    const id = e.target.value;
                    const counts = categories.some((c) => c.id === id && !c.neutral);
                    set({
                      category_id: id,
                      subcategory_id: "",
                      ...(counts ? {} : { parts: [] }),
                    });
                  }}
                  className={FIELD}
                >
                  <option value="">
                    {item ? "Sem categoria" : "Pelas regras (ou sem categoria)"}
                  </option>
                  <optgroup label={kind === "expense" ? "Gastos" : "Receitas"}>
                    {counted.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
              <SubcategoryField
                category={draft.category_id === OWN_MONEY ? "" : draft.category_id}
                value={draft.subcategory_id}
                options={subcategories}
                onChange={(id) => set({ subcategory_id: id })}
                onCreated={onReload}
              />
            </div>
          )}
          {splits && (subcategory?.help || category?.help) && (
            <p className="text-muted -mt-2 text-sm">
              {subcategory?.help ? `${subcategory.name}: ${subcategory.help}` : category?.help}
            </p>
          )}
          {suggested !== null && draft.category_id === suggested && (
            <p className="text-muted -mt-2 text-sm">
              Categoria sugerida pelo app. Confira antes de salvar.
            </p>
          )}
          <div className="flex flex-col text-sm empty:hidden">
            {canTeach && (
              <Check checked={similar} onChange={setSimilar}>
                Usar esta categoria também nos parecidos, agora e nos próximos
              </Check>
            )}
            {canTeach && similar && (draft.name.trim() !== "" || draft.tags.trim() !== "") && (
              <Check checked={details} onChange={setDetails}>
                Levar junto o nome e as etiquetas
              </Check>
            )}
            {differs && (
              <Check checked={fixRule} onChange={setFixRule}>
                <span className="min-w-0 break-words">
                  A regra “{rule.pattern}” diz{" "}
                  {categories.find((c) => c.id === rule.category_id)?.name ?? "outra categoria"}.
                  Mudar a regra para {category.name}
                  {category.neutral && subcategory && `, ${subcategory.name}`}
                </span>
              </Check>
            )}
            {splits && out && (
              <Check checked={fixed} onChange={(is_fixed) => set({ is_fixed })}>
                É um gasto fixo
              </Check>
            )}
          </div>
        </div>

        <div className="border-line flex min-w-0 flex-col border-b">
          {transfer === null && (
            <div className="flex flex-col gap-4 pb-4">
              <PurposeField
                options={purposes}
                value={draft.purpose}
                onChange={(purpose) => setDraft(withPurpose(draft, purpose, opened, isNeutral))}
              />
              {moving && (
                <MoveField
                  draft={draft}
                  accounts={usable.filter(
                    (a) => a.currency === currency && a.id !== draft.account_id,
                  )}
                  neutral={neutral}
                  subcategories={subcategories}
                  onReload={onReload}
                  onCategory={onChanged}
                  set={set}
                />
              )}
              {draft.purpose === "people" && parcel && <ParcelNote value={money(sums.value)} />}
              {draft.purpose === "people" && (
                <PeopleSection
                  draft={draft}
                  set={set}
                  money={money}
                  unnamed={entry?.people.length === 0 ? (item?.own_share ?? null) : null}
                />
              )}
              {draft.purpose === "owed" && <DebtsSection draft={draft} set={set} money={money} />}
              {draft.purpose === "refund" && links}
            </div>
          )}
          {item === null && (
            <Section
              title="Parcelas e repetição"
              info={
                draft.repeat === "once"
                  ? "Só uma vez"
                  : draft.repeat === "every"
                    ? "Repete"
                    : `${draft.count} parcelas`
              }
              open={draft.repeat !== "once"}
            >
              <Segmented
                label="Este lançamento se repete?"
                value={draft.repeat}
                onChange={(repeat) => set({ repeat })}
                options={[
                  { value: "once", label: "Só uma vez" },
                  { value: "installments", label: "Parcelado" },
                  { value: "every", label: "Repete" },
                ]}
              />
              {draft.repeat === "installments" && (
                <>
                  <div className="grid grid-cols-2 gap-3">
                    <label className={LABEL}>
                      Em quantas parcelas
                      <input
                        inputMode="numeric"
                        value={draft.count}
                        onChange={(e) => set({ count: digits(e.target.value) })}
                        className={FIELD}
                      />
                    </label>
                    <label className={LABEL}>
                      Qual delas é a desta data
                      <input
                        inputMode="numeric"
                        value={draft.number}
                        onChange={(e) => set({ number: digits(e.target.value) })}
                        className={FIELD}
                      />
                    </label>
                  </div>
                  <InstallmentNote draft={draft} isCard={isCard} money={money} />
                </>
              )}
              {draft.repeat === "every" && (
                <>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className={LABEL}>
                      De quanto em quanto tempo
                      <select
                        value={draft.months}
                        onChange={(e) => set({ months: e.target.value })}
                        className={FIELD}
                      >
                        <option value="1">Todo mês</option>
                        <option value="2">A cada 2 meses</option>
                        <option value="3">A cada 3 meses</option>
                        <option value="6">A cada 6 meses</option>
                        <option value="12">Todo ano</option>
                      </select>
                    </label>
                    <label className={LABEL}>
                      Último mês (opcional)
                      <input
                        type="month"
                        value={draft.end}
                        min={draft.posted_on.slice(0, 7)}
                        onChange={(e) => set({ end: e.target.value })}
                        className={FIELD}
                      />
                    </label>
                  </div>
                  <p className="text-muted text-sm">
                    Este já conta como o deste mês. Os próximos aparecem em “Recorrentes do mês”.
                  </p>
                </>
              )}
            </Section>
          )}
          {splits && (
            <Section
              title="Várias categorias"
              info={
                draft.parts.length === 0
                  ? "Uma só"
                  : count(draft.parts.length + 1, "categoria", "categorias")
              }
              open={draft.parts.length > 0}
            >
              {parcel && <ParcelNote value={money(sums.value)} />}
              <PartsSection
                draft={draft}
                set={set}
                money={money}
                options={counted}
                subcategories={subcategories}
                onSubcategories={onReload}
              />
            </Section>
          )}
          {draft.purpose === "people" && (
            <Section
              title="Já me devolveram"
              info={
                linked === 0
                  ? "Nada ligado"
                  : `${count(linked, "ligação", "ligações")}, ${money(sums?.linked ?? "0.00")}`
              }
              reach={showLinks}
              open={linked > 0 || showLinks || (item !== null && notice === "")}
            >
              {links}
            </Section>
          )}
          {billed && days && account && out && /^\d{4}-\d{2}-\d{2}$/.test(draft.posted_on) && (
            <Section title="Dívida com o cartão" info={null} open>
              <CardDebt
                card={account}
                month={shiftMonth(invoiceMonth(draft.posted_on, days), Number(shift))}
                money={money}
              />
            </Section>
          )}
          {item && out && item.currency === "BRL" && splits && (
            <Section
              title={isCard ? "Pagar só esta compra com outro dinheiro" : "De onde saiu o dinheiro"}
              info={isCard ? "Exceção" : null}
            >
              <PaidBySection id={item.id} money={money} />
            </Section>
          )}
          {out && !isCard && splits && (
            <label className={LABEL}>
              Forma de pagamento
              <select
                value={draft.paid_with}
                onChange={(e) => set({ paid_with: e.target.value as Draft["paid_with"] })}
                className={`${FIELD} sm:w-72`}
              >
                <WayOptions />
              </select>
            </label>
          )}
          <Section
            title="Lembrete e pessoas"
            info={[draft.reminder.trim(), ...draft.related].filter(Boolean).join(" · ") || null}
            open={draft.reminder !== "" || draft.related.length > 0}
          >
            <ReminderFields draft={draft} set={set} />
            <RelatedPeople draft={draft} set={set} names={names} />
          </Section>
          <Section
            title="Data de referência, observação e comprovante"
            info={
              [
                draft.reference_on && formatDate(draft.reference_on),
                draft.note.trim() && "Observação",
                draft.tags.trim(),
                draft.reconciled && "Conferido",
              ]
                .filter(Boolean)
                .join(" · ") || null
            }
            open={draft.note !== "" || draft.tags !== "" || draft.reference_on !== ""}
          >
            <label className={LABEL}>
              Data de referência (opcional)
              <input
                type="date"
                value={draft.reference_on}
                onChange={(e) => set({ reference_on: e.target.value })}
                aria-describedby={`${key}-referencia`}
                className={`${FIELD} sm:w-52`}
              />
              <span id={`${key}-referencia`} className="text-muted font-normal">
                Quando aconteceu de verdade. O mês em que conta continua o da data do lançamento.
              </span>
            </label>

            <label className={LABEL}>
              Observação
              <input
                value={draft.note}
                maxLength={500}
                onChange={(e) => set({ note: e.target.value })}
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Etiquetas, separadas por vírgula
              <input
                value={draft.tags}
                onChange={(e) => set({ tags: e.target.value })}
                placeholder="viagem, saúde"
                className={FIELD}
              />
            </label>
            <Check checked={draft.reconciled} onChange={(reconciled) => set({ reconciled })}>
              Conferido com o banco
            </Check>
            {item ? (
              <>
                <TransactionReceipts item={item} />
                <EntryChanges item={item} />
              </>
            ) : (
              <label className={LABEL}>
                Comprovante (PDF ou foto, até 2 MB)
                <input
                  type="file"
                  accept={RECEIPT_ACCEPT}
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  className="max-w-full text-sm"
                />
              </label>
            )}
            {out && (
              <label className={LABEL}>
                Garantia até (opcional; vai para a aba Garantias)
                <input
                  type="date"
                  value={warranty}
                  min={draft.posted_on}
                  onChange={(e) => setWarranty(e.target.value)}
                  className={`${FIELD} sm:w-52`}
                />
              </label>
            )}
          </Section>
        </div>
      </div>

      {/* Sempre à vista no computador; no celular os botões empilhados tomariam a tela. */}
      <div className="bg-surface border-line flex flex-col gap-3 sm:sticky sm:bottom-0 sm:z-10 sm:-mx-6 sm:-mb-6 sm:border-t sm:px-6 sm:py-4">
        {saved && error === null && (
          <p role="status" className="text-gain text-sm">
            Salvo. Pode lançar o próximo.
          </p>
        )}
        <p id={`${key}-erro`} role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" disabled={busy} className={`${BTN_PRIMARY} max-sm:w-full`}>
            {busy ? "Salvando…" : onNext ? "Salvar e ir para o próximo" : "Salvar"}
          </button>
          {onNext && (
            <button
              type="button"
              disabled={busy}
              onClick={() => save("close")}
              className={`${BTN_SECONDARY} max-sm:w-full`}
            >
              Salvar e fechar
            </button>
          )}
          {item === null && onAnother && (
            <button
              type="button"
              disabled={busy}
              onClick={() => save("another")}
              className={`${BTN_SECONDARY} max-sm:w-full`}
            >
              Salvar e lançar outro
            </button>
          )}
          {item && (item.origin === "manual" || item.origin === "bank") && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const sure = await confirm(
                    item.origin === "bank"
                      ? "Ele sai do saldo da conta e dos totais. Se o banco ainda mostrar esta compra, ela volta na próxima atualização. Fica 30 dias na Lixeira."
                      : "Ele sai do saldo da conta e dos totais. Fica 30 dias na Lixeira, se mudar de ideia.",
                    { title: "Excluir este lançamento?", confirmLabel: "Excluir" },
                  );
                  if (!sure) return;
                  await api.deleteFinanceTransaction(item.id);
                  await onChanged();
                  onClose();
                })
              }
              className={`${ROW_QUIET} text-loss sm:ml-auto`}
            >
              Excluir
            </button>
          )}
        </div>
      </div>
    </form>
  );
}

const digits = (text: string) => text.replace(/\D/g, "").slice(0, 3);

function Check({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <label className="flex min-h-11 items-center gap-3 text-sm">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="accent-brand size-4 shrink-0"
      />
      {children}
    </label>
  );
}

function ParcelNote({ value }: { value: string }) {
  return (
    <p className="text-muted text-sm">
      A conta aqui é a da parcela desta data ({value}), não a da compra inteira.
    </p>
  );
}

function InstallmentNote({
  draft,
  isCard,
  money,
}: {
  draft: Draft;
  isCard: boolean;
  money: (value: string) => string;
}) {
  const total = sumsOf({ ...draft, repeat: "once" })?.value;
  const parcels = Number(draft.count);
  if (!total || parcels < 2) return null;
  const [first, each] = installmentValues(total, parcels);
  return (
    <p role="status" className={NOTICE}>
      {first === each
        ? `${parcels} parcelas de ${money(each)}. `
        : `A 1ª de ${money(first)} e ${count(parcels - 1, "outra", "outras")} de ${money(each)}. `}
      {isCard
        ? "As próximas aparecem nas faturas dos outros meses."
        : "As próximas entram como recorrente, até a última."}
    </p>
  );
}

"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState, type ReactNode } from "react";

import { CardHeader, Card, Pulse } from "@/components/card";
import { usePortfolio } from "@/components/portfolio-provider";
import { IssuesNotice } from "@/components/issues-notice";
import { RevealGate } from "@/components/reveal-gate";
import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import * as api from "@/lib/api";
import type { SheetApplied, SheetGroup, SheetPreview, SheetTab } from "@/lib/api";
import { count, pick } from "@/lib/plural";
import {
  describeIncome,
  describeTrade,
  diffIncome,
  diffTrade,
  type FieldDiff,
} from "@/lib/sheet-diff";

type State =
  | { kind: "loading" }
  | { kind: "ready"; plan: SheetPreview }
  | { kind: "saving"; plan: SheetPreview }
  | { kind: "done"; result: SheetApplied }
  | { kind: "error"; message: string };

const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : "Erro inesperado. Tente de novo.";

/** Como a tela chama os itens de cada aba e como os descreve. */
type Words<T> = {
  change: [string, string];
  create: [string, string];
  missing: [string, string];
  remove: [string, string];
  problem: [string, string];
  deleteLabel: string;
  describe: (item: T) => string;
  diff: (before: T, after: T) => FieldDiff[];
};

const TRADES: Words<api.SheetTrade> = {
  change: ["lançamento muda", "lançamentos mudam"],
  create: ["lançamento novo", "lançamentos novos"],
  missing: [
    "lançamento da carteira não está na planilha",
    "lançamentos da carteira não estão na planilha",
  ],
  remove: ["lançamento será excluído", "lançamentos serão excluídos"],
  problem: [
    "linha com problema fica como está na carteira",
    "linhas com problema ficam como estão na carteira",
  ],
  deleteLabel: "Excluir da carteira o que eu tirei da planilha",
  describe: describeTrade,
  diff: diffTrade,
};

const INCOME: Words<api.SheetIncome> = {
  change: ["provento muda", "proventos mudam"],
  create: ["provento novo", "proventos novos"],
  missing: [
    "provento da carteira não está na planilha",
    "proventos da carteira não estão na planilha",
  ],
  remove: ["provento será excluído", "proventos serão excluídos"],
  problem: [
    "linha de Proventos com problema fica como está na carteira",
    "linhas de Proventos com problema ficam como estão na carteira",
  ],
  deleteLabel: "Excluir da carteira os proventos que eu tirei da planilha",
  describe: describeIncome,
  diff: diffIncome,
};

/**
 * Antes e depois da planilha editada. Nada é gravado até "Gravar"; a API recusa se a
 * carteira mudou desde a conferência, e aí a conferência é refeita.
 */
export function SheetReview({ file, onClose }: { file: File; onClose: () => void }) {
  const { hidden, refresh } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const [deleteMissing, setDeleteMissing] = useState(false);
  const [deleteMissingIncome, setDeleteMissingIncome] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const plan = await api.previewTradeSheet(file);
      setSkipped(new Set());
      setDeleteMissing(false);
      setDeleteMissingIncome(false);
      setState({ kind: "ready", plan });
    } catch (error) {
      setState({ kind: "error", message: messageOf(error) });
    }
  }, [file]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- só muda depois da resposta
    void load();
  }, [load]);

  function toggle(key: string) {
    setSkipped((current) => {
      const next = new Set(current);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  }

  async function save(plan: SheetPreview) {
    setNotice(null);
    setState({ kind: "saving", plan });
    try {
      const result = await api.applyTradeSheet(file, {
        fingerprint: plan.fingerprint,
        skipped: [...skipped],
        deleteMissing,
        deleteMissingIncome,
      });
      setState({ kind: "done", result });
      await refresh();
    } catch (error) {
      setNotice(messageOf(error));
      if (error instanceof api.ApiError && error.status === 409) await load();
      else setState({ kind: "ready", plan });
    }
  }

  function chosen<T>(group: SheetGroup<T>) {
    return group.total - group.items.filter((item) => skipped.has(item.key)).length;
  }
  function chosenIn<T>(tab: SheetTab<T>, withMissing: boolean) {
    return chosen(tab.updates) + chosen(tab.creates) + (withMissing ? chosen(tab.missing) : 0);
  }

  if (state.kind === "loading")
    return <Pulse label="Comparando com a carteira…" className="bg-surface h-40 rounded-2xl" />;
  if (state.kind === "error")
    return (
      <Card>
        <p role="alert" className="text-sm">
          <span className="text-loss font-semibold">Não deu para ler a planilha.</span>{" "}
          {state.message}
        </p>
        <button type="button" onClick={onClose} className={`${BTN_SECONDARY} self-start`}>
          Fechar
        </button>
      </Card>
    );
  if (state.kind === "done") {
    const { updated, created, deleted, income_updated, income_created, income_deleted } =
      state.result;
    return (
      <Card>
        <p role="status" className="text-sm">
          <span className="font-semibold">Carteira atualizada.</span>{" "}
          {[
            updated && count(updated, "lançamento corrigido", "lançamentos corrigidos"),
            created && count(created, "lançamento novo", "lançamentos novos"),
            deleted && count(deleted, "lançamento excluído", "lançamentos excluídos"),
            income_updated && count(income_updated, "provento corrigido", "proventos corrigidos"),
            income_created && count(income_created, "provento novo", "proventos novos"),
            income_deleted && count(income_deleted, "provento excluído", "proventos excluídos"),
          ]
            .filter(Boolean)
            .join(", ")}
          . Posições, aportes, Visão geral e Patrimônio já foram refeitos.
        </p>
        <IssuesNotice />
        <div className="flex flex-wrap gap-2">
          <Link href="/proventos?conferir=1" className={BTN_SECONDARY}>
            Conferir os proventos
          </Link>
          <button type="button" onClick={onClose} className={BTN_SECONDARY}>
            Fechar
          </button>
        </div>
      </Card>
    );
  }

  const { plan } = state;
  const saving = state.kind === "saving";
  const { income } = plan;
  const total =
    chosenIn(plan, deleteMissing) + (income ? chosenIn(income, deleteMissingIncome) : 0);
  const found = [plan, income].reduce(
    (sum, tab) => sum + (tab ? tab.updates.total + tab.creates.total + tab.missing.total : 0),
    0,
  );
  const nothing = found === 0;
  const unknown = plan.unknown_ids + (income?.unknown_ids ?? 0);

  return (
    <Card labelledBy="conferir-planilha">
      <CardHeader
        id="conferir-planilha"
        title="Confira as mudanças da planilha"
        subtitle={
          nothing
            ? "A planilha está igual à carteira. Não há nada para gravar."
            : "Nada foi gravado ainda. Desmarque o que não quiser mudar."
        }
      />
      {notice && (
        <p role="alert" className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          {notice}
        </p>
      )}
      <Problems tab={plan} words={TRADES} />
      {income && <Problems tab={income} words={INCOME} />}
      {income && income.derived_ignored > 0 && (
        <p className="bg-mist rounded-xl p-3 text-sm">
          {count(
            income.derived_ignored,
            "provento por cota tem quantidade ou total diferente",
            "proventos por cota têm quantidade ou total diferente",
          )}{" "}
          na planilha, e isso não muda nada: o app calcula os dois pela posição na data com. Para
          mudar, corrija o valor por cota, ou apague-o e digite o total.
        </p>
      )}
      {unknown > 0 && (
        <p className="bg-mist rounded-xl p-3 text-sm">
          {count(unknown, "linha não tem correspondente", "linhas não têm correspondente")} nesta
          carteira: a planilha é de outra carteira, ou o item foi excluído. Elas entram como novas
          quando não há um parecido aqui.
        </p>
      )}

      <RevealGate hidden={hidden && !nothing}>
        <TabChanges
          tab={plan}
          words={TRADES}
          skipped={skipped}
          onToggle={toggle}
          deleting={deleteMissing}
          onDeleting={setDeleteMissing}
        />
        {income && (
          <TabChanges
            tab={income}
            words={INCOME}
            skipped={skipped}
            onToggle={toggle}
            deleting={deleteMissingIncome}
            onDeleting={setDeleteMissingIncome}
          />
        )}
        <div className="flex flex-wrap gap-2">
          {!nothing && (
            <button
              type="button"
              disabled={saving || total === 0}
              onClick={() => void save(plan)}
              className={BTN_PRIMARY}
            >
              {saving ? "Gravando…" : `Gravar ${count(total, "mudança")}`}
            </button>
          )}
          <button type="button" disabled={saving} onClick={onClose} className={BTN_SECONDARY}>
            {nothing ? "Fechar" : "Cancelar"}
          </button>
        </div>
      </RevealGate>
    </Card>
  );
}

function Problems<T>({ tab, words }: { tab: SheetTab<T>; words: Words<T> }) {
  if (tab.error_total === 0) return null;
  return (
    <details className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm" open>
      <summary className="cursor-pointer font-semibold">
        {count(tab.error_total, ...words.problem)}
      </summary>
      <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto">
        {tab.errors.map((error) => (
          <li key={`${error.line}-${error.message}`}>
            {error.line > 0 && `Linha ${error.line}: `}
            {error.message}
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Corrigidos, novos e ausentes de uma aba. */
function TabChanges<T extends { ticker: string }>({
  tab,
  words,
  skipped,
  onToggle,
  deleting,
  onDeleting,
}: {
  tab: SheetTab<T>;
  words: Words<T>;
  skipped: ReadonlySet<string>;
  onToggle: (key: string) => void;
  deleting: boolean;
  onDeleting: (value: boolean) => void;
}) {
  const line = (item: T | null) =>
    item && (
      <>
        <span className="font-semibold">{item.ticker}</span> {words.describe(item)}
      </>
    );
  return (
    <>
      <Group
        title={count(tab.updates.total, ...words.change)}
        group={tab.updates}
        skipped={skipped}
        onToggle={onToggle}
      >
        {({ before, after }) =>
          before &&
          after && (
            <>
              {line(before)}
              <Differences fields={words.diff(before, after)} />
            </>
          )
        }
      </Group>
      <Group
        title={count(tab.creates.total, ...words.create)}
        group={tab.creates}
        skipped={skipped}
        onToggle={onToggle}
      >
        {({ after }) => line(after)}
      </Group>
      {tab.missing.total > 0 && (
        <div className="flex flex-col gap-3">
          <p className="text-sm">
            {count(tab.missing.total, ...words.missing)}.{" "}
            {tab.can_delete_missing
              ? pick(
                  tab.missing.total,
                  "Ele continua na carteira, a não ser que você marque a opção abaixo.",
                  "Eles continuam na carteira, a não ser que você marque a opção abaixo.",
                )
              : "Nada é excluído: para excluir pela planilha, a aba precisa da coluna id, de pelo menos uma linha e de nenhuma com problema."}
          </p>
          {tab.can_delete_missing && (
            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={deleting}
                onChange={(event) => onDeleting(event.target.checked)}
                className="mt-0.5 size-4 accent-[var(--brand)]"
              />
              <span className="font-semibold">{words.deleteLabel}</span>
            </label>
          )}
          {deleting && (
            <Group
              title={count(tab.missing.total, ...words.remove)}
              group={tab.missing}
              skipped={skipped}
              onToggle={onToggle}
            >
              {({ before }) => line(before)}
            </Group>
          )}
        </div>
      )}
    </>
  );
}

function Differences({ fields }: { fields: FieldDiff[] }) {
  return (
    <span className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
      {fields.map((field) => (
        <span key={field.label} className="tabular-nums">
          <span className="text-muted">{field.label}: </span>
          <del className="text-muted">
            <span className="sr-only">antes </span>
            {field.before}
          </del>{" "}
          <span aria-hidden>→</span>{" "}
          <ins className="font-semibold no-underline">
            <span className="sr-only">depois </span>
            {field.after}
          </ins>
        </span>
      ))}
    </span>
  );
}

function Group<T>({
  title,
  group,
  skipped,
  onToggle,
  children,
}: {
  title: string;
  group: SheetGroup<T>;
  skipped: ReadonlySet<string>;
  onToggle: (key: string) => void;
  children: (change: api.SheetChange<T>) => ReactNode;
}) {
  const id = useId();
  if (group.total === 0) return null;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="font-semibold">
        {title}
      </h3>
      <div
        role="group"
        aria-labelledby={id}
        // Lista longa rola por dentro: o foco permite rolar pelo teclado.
        tabIndex={0}
        className="border-line focus-visible:outline-brand max-h-96 overflow-y-auto rounded-xl border focus-visible:outline-2"
      >
        <ul className="divide-line divide-y">
          {group.items.map((change) => (
            <li key={change.key}>
              <label className="hover:bg-mist flex cursor-pointer items-start gap-3 p-3 text-sm">
                <input
                  type="checkbox"
                  checked={!skipped.has(change.key)}
                  onChange={() => onToggle(change.key)}
                  className="mt-0.5 size-4 shrink-0 accent-[var(--brand)]"
                />
                <span className="min-w-0 flex-1">{children(change)}</span>
                {change.line !== null && (
                  <span className="text-muted shrink-0 text-xs">linha {change.line}</span>
                )}
              </label>
            </li>
          ))}
        </ul>
      </div>
      {group.total > group.items.length && (
        <p className="text-muted text-xs">
          Mostrando {group.items.length} de {group.total}. Os outros também entram ao gravar.
        </p>
      )}
    </section>
  );
}

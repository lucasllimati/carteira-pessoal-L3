"use client";

import { useCallback, useEffect, useId, useState, type ReactNode } from "react";

import { CardHeader, Card, Pulse } from "@/components/card";
import { usePortfolio } from "@/components/portfolio-provider";
import { RevealGate } from "@/components/reveal-gate";
import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import * as api from "@/lib/api";
import type { SheetApplied, SheetChange, SheetGroup, SheetPreview } from "@/lib/api";
import { count, pick } from "@/lib/plural";
import { describeTrade, diffTrade } from "@/lib/sheet-diff";

type State =
  | { kind: "loading" }
  | { kind: "ready"; plan: SheetPreview }
  | { kind: "saving"; plan: SheetPreview }
  | { kind: "done"; result: SheetApplied }
  | { kind: "error"; message: string };

const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : "Erro inesperado. Tente de novo.";

/**
 * Antes e depois da planilha editada. Nada é gravado até "Gravar"; a API recusa se a
 * carteira mudou desde a conferência, e aí a conferência é refeita.
 */
export function SheetReview({ file, onClose }: { file: File; onClose: () => void }) {
  const { hidden, refresh } = usePortfolio();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const [deleteMissing, setDeleteMissing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const plan = await api.previewTradeSheet(file);
      setSkipped(new Set());
      setDeleteMissing(false);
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
      });
      setState({ kind: "done", result });
      await refresh();
    } catch (error) {
      setNotice(messageOf(error));
      if (error instanceof api.ApiError && error.status === 409) await load();
      else setState({ kind: "ready", plan });
    }
  }

  const chosen = (group: SheetGroup) =>
    group.total - group.items.filter((item) => skipped.has(item.key)).length;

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
    const { updated, created, deleted } = state.result;
    return (
      <Card>
        <p role="status" className="text-sm">
          <span className="font-semibold">Carteira atualizada.</span>{" "}
          {[
            updated && count(updated, "lançamento corrigido", "lançamentos corrigidos"),
            created && count(created, "lançamento novo", "lançamentos novos"),
            deleted && count(deleted, "lançamento excluído", "lançamentos excluídos"),
          ]
            .filter(Boolean)
            .join(", ")}
          .
        </p>
        <button type="button" onClick={onClose} className={`${BTN_SECONDARY} self-start`}>
          Fechar
        </button>
      </Card>
    );
  }

  const { plan } = state;
  const saving = state.kind === "saving";
  const total =
    chosen(plan.updates) + chosen(plan.creates) + (deleteMissing ? chosen(plan.missing) : 0);
  const nothing = plan.updates.total + plan.creates.total + plan.missing.total === 0;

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
      {plan.error_total > 0 && (
        <details className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm" open>
          <summary className="cursor-pointer font-semibold">
            {count(
              plan.error_total,
              "linha com problema fica como está na carteira",
              "linhas com problema ficam como estão na carteira",
            )}
          </summary>
          <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto">
            {plan.errors.map((error) => (
              <li key={`${error.line}-${error.message}`}>
                {error.line > 0 && `Linha ${error.line}: `}
                {error.message}
              </li>
            ))}
          </ul>
        </details>
      )}
      {plan.unknown_ids > 0 && (
        <p className="bg-mist rounded-xl p-3 text-sm">
          {count(
            plan.unknown_ids,
            "linha não tem lançamento correspondente",
            "linhas não têm lançamento correspondente",
          )}{" "}
          nesta carteira: a planilha é de outra carteira, ou o lançamento foi excluído. Elas entram
          como novas quando não há um lançamento parecido aqui.
        </p>
      )}

      <RevealGate hidden={hidden && !nothing}>
        <Group
          title={count(plan.updates.total, "lançamento muda", "lançamentos mudam")}
          group={plan.updates}
          skipped={skipped}
          onToggle={toggle}
        >
          {(change) => <UpdateText change={change} />}
        </Group>
        <Group
          title={count(plan.creates.total, "lançamento novo", "lançamentos novos")}
          group={plan.creates}
          skipped={skipped}
          onToggle={toggle}
        >
          {({ after }) =>
            after && (
              <>
                <span className="font-semibold">{after.ticker}</span> {describeTrade(after)}
              </>
            )
          }
        </Group>
        {plan.missing.total > 0 && (
          <div className="flex flex-col gap-3">
            <p className="text-sm">
              {count(
                plan.missing.total,
                "lançamento da carteira não está na planilha",
                "lançamentos da carteira não estão na planilha",
              )}
              .{" "}
              {plan.can_delete_missing
                ? pick(
                    plan.missing.total,
                    "Ele continua na carteira, a não ser que você marque a opção abaixo.",
                    "Eles continuam na carteira, a não ser que você marque a opção abaixo.",
                  )
                : "Nada é excluído: para excluir pela planilha, ela precisa da coluna id e de nenhuma linha com problema."}
            </p>
            {plan.can_delete_missing && (
              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={deleteMissing}
                  onChange={(event) => setDeleteMissing(event.target.checked)}
                  className="mt-0.5 size-4 accent-[var(--brand)]"
                />
                <span className="font-semibold">
                  Excluir da carteira o que eu tirei da planilha
                </span>
              </label>
            )}
            {deleteMissing && (
              <Group
                title={count(
                  plan.missing.total,
                  "lançamento será excluído",
                  "lançamentos serão excluídos",
                )}
                group={plan.missing}
                skipped={skipped}
                onToggle={toggle}
              >
                {({ before }) =>
                  before && (
                    <>
                      <span className="font-semibold">{before.ticker}</span> {describeTrade(before)}
                    </>
                  )
                }
              </Group>
            )}
          </div>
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

function UpdateText({ change }: { change: SheetChange }) {
  const { before, after } = change;
  if (!before || !after) return null;
  return (
    <>
      <span className="font-semibold">{before.ticker}</span> {describeTrade(before)}
      <span className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
        {diffTrade(before, after).map((field) => (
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
    </>
  );
}

function Group({
  title,
  group,
  skipped,
  onToggle,
  children,
}: {
  title: string;
  group: SheetGroup;
  skipped: ReadonlySet<string>;
  onToggle: (key: string) => void;
  children: (change: SheetChange) => ReactNode;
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

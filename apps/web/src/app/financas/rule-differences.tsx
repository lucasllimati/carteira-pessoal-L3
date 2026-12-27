"use client";

import { useState } from "react";

import { BTN_SECONDARY, CARD, CARD_TITLE, ROW_LINK, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

const load = () => whenFree(api.listRuleDifferences);

/** Regras que a pessoa vem corrigindo à mão: um toque muda a regra. É um extra: se falhar, some. */
export function RuleDifferences({
  categories,
  onSaved,
}: {
  categories: FinanceCategory[];
  onSaved: (text: string) => Promise<void>;
}) {
  const { state, reload } = useResource(load);
  const [kept, setKept] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const keyOf = (item: api.RuleDifference) => `${item.rule.id}|${item.category_id}`;
  const items =
    state.kind === "ready"
      ? state.data.filter((item) => names.has(item.category_id) && !kept.has(keyOf(item)))
      : [];
  if (items.length === 0) return null;

  async function change(item: api.RuleDifference) {
    setBusy(true);
    setError(null);
    try {
      const result = await api.updateFinanceRule(item.rule.id, {
        ...item.rule,
        category_id: item.category_id,
        subcategory_id: null, // a de antes é da outra categoria
      });
      await Promise.all([
        reload(),
        onSaved(
          `Regra ajustada: ${count(result.recategorized, "lançamento mudou", "lançamentos mudaram")} de categoria.`,
        ),
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="regras-diferentes" className={CARD}>
      <div>
        <h2 id="regras-diferentes" className={CARD_TITLE}>
          Você tem escolhido outra categoria
        </h2>
        <p className={SUBTITLE}>A regra diz uma coisa e você corrige à mão. Quer mudar a regra?</p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {items.map((item) => (
          <li
            key={keyOf(item)}
            className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
          >
            <p className="min-w-0 flex-1 basis-64 break-words">
              <strong className="font-semibold">{item.rule.pattern}</strong> diz{" "}
              {names.get(item.rule.category_id) ?? "outra categoria"}; você escolheu{" "}
              <strong className="font-semibold">{names.get(item.category_id)}</strong>{" "}
              {count(item.times, "vez", "vezes")}.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={busy}
                onClick={() => void change(item)}
                className={BTN_SECONDARY}
              >
                Mudar para {names.get(item.category_id)}
                <span className="sr-only"> na regra {item.rule.pattern}</span>
              </button>
              <button
                type="button"
                onClick={() => setKept((old) => new Set([...old, keyOf(item)]))}
                className={ROW_LINK}
              >
                Deixar<span className="sr-only"> a regra {item.rule.pattern} como está</span>
              </button>
            </div>
          </li>
        ))}
      </ul>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </section>
  );
}

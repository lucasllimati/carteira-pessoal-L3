"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, NOTICE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";

const KINDS: { kind: api.LinkKind; label: string; effect: string }[] = [
  {
    kind: "refund",
    label: "Devoluções ligadas a gastos",
    effect: "O gasto volta a contar inteiro, e a devolução volta a contar como entrada.",
  },
  {
    kind: "transfer",
    label: "Transferências entre contas e faturas pagas",
    effect: "Cada lado volta a contar como gasto e entrada até você ligar de novo.",
  },
  {
    kind: "money",
    label: "De onde saiu o dinheiro de cada compra",
    effect: "Os resgates da caixinha e as entradas que você escolheu. Nenhum total muda.",
  },
  {
    kind: "checked",
    label: "Marcas de conferido com o banco",
    effect: "O ✓ some, e o lançamento volta para “Só os não conferidos”.",
  },
];

/** Quantos vínculos o mês tem, quais limpar e o que acontece com os totais antes de confirmar. */
export function ClearLinks({
  month,
  onDone,
}: {
  month: string;
  onDone: (text: string) => Promise<void>;
}) {
  const load = useCallback(() => api.getMonthLinks(month), [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-mist h-40 animate-pulse rounded-xl">
        <span className="sr-only">Contando os vínculos…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <ClearLinksForm month={month} found={state.data} onDone={onDone} />;
}

export function ClearLinksForm({
  month,
  found,
  onDone,
}: {
  month: string;
  found: api.MonthLinks;
  onDone: (text: string) => Promise<void>;
}) {
  // O conferido não é um vínculo: só sai se a pessoa marcar.
  const [chosen, setChosen] = useState<ReadonlySet<api.LinkKind>>(
    () => new Set(KINDS.map((k) => k.kind).filter((k) => k !== "checked" && found[k] > 0)),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const total = [...chosen].reduce((sum, kind) => sum + found[kind], 0);

  async function clear() {
    setBusy(true);
    setError(null);
    try {
      const { cleared } = await api.clearMonthLinks(month, [...chosen]);
      await onDone(
        `${count(cleared, "vínculo limpo", "vínculos limpos")}. Agora é só ligar de novo.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      setBusy(false);
    }
  }

  if (KINDS.every(({ kind }) => found[kind] === 0))
    return <p className="text-sm">Nenhum vínculo em {formatMonthLong(month)}.</p>;
  return (
    <div className="flex flex-col gap-4 text-sm">
      <p>
        Escolha o que limpar em <strong>{formatMonthLong(month)}</strong>. Entra também o vínculo
        com um lançamento de outro mês.
      </p>
      <fieldset className="flex flex-col gap-3">
        <legend className="sr-only">O que limpar</legend>
        {KINDS.map(({ kind, label, effect }) => (
          <label key={kind} className="flex min-h-11 items-start gap-3">
            <input
              type="checkbox"
              disabled={busy || found[kind] === 0}
              checked={chosen.has(kind)}
              onChange={(event) => {
                const next = new Set(chosen);
                if (event.target.checked) next.add(kind);
                else next.delete(kind);
                setChosen(next);
              }}
              className="accent-brand mt-0.5 size-4 shrink-0"
            />
            <span>
              <span className="block font-medium">
                {label} ({found[kind]})
              </span>
              <span className="text-muted block text-xs">{effect}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <p className={NOTICE}>
        <strong>Continuam como estão:</strong> os lançamentos, nome e descrição, categoria,
        subcategoria, etiquetas, anotações, valores e quem deve. Não dá para desfazer: para ter o
        vínculo de volta, ligue de novo.
      </p>
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
      <button
        type="button"
        disabled={busy || total === 0}
        onClick={() => void clear()}
        className={`${BTN_PRIMARY} self-start max-sm:w-full`}
      >
        {busy ? "Limpando…" : `Limpar ${total}`}
      </button>
    </div>
  );
}

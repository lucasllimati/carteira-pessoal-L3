"use client";

import { useCallback, useId, useState } from "react";

import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import type { Run } from "./resolve-panel";

/** Caixinha, cofrinho, porquinho: guardar e tirar não é gasto nem renda. */
export function SavingsCard({
  month,
  hidden,
  busy,
  run,
}: {
  month: string;
  hidden: boolean;
  busy: boolean;
  run: Run;
}) {
  const load = useCallback(() => whenFree(() => api.getSavings(month)), [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-32 animate-pulse rounded-2xl">
        <span className="sr-only">Procurando movimentos de caixinha…</span>
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <section aria-label="Caixinhas" className={CARD}>
        <p className="text-muted text-sm">Não deu para procurar as caixinhas agora.</p>
        <button
          type="button"
          onClick={() => void reload()}
          className={`${BTN_SECONDARY} self-start`}
        >
          Tentar de novo
        </button>
      </section>
    );
  }
  return (
    <SavingsFound
      data={state.data}
      hidden={hidden}
      busy={busy}
      onLeaveOut={(patterns) =>
        void run(async () => {
          await api.leaveSavingsOut(patterns);
          await reload();
        })
      }
    />
  );
}

export function SavingsFound({
  data,
  hidden,
  busy,
  onLeaveOut,
}: {
  data: api.Savings;
  hidden: boolean;
  busy: boolean;
  onLeaveOut: (patterns: string[]) => void;
}) {
  const [skipped, setSkipped] = useState<string[]>([]);
  const chosen = data.found.map((box) => box.pattern).filter((p) => !skipped.includes(p));
  const brl = (value: string) => formatMoney(value, "BRL", hidden);
  const form = (
    <WriteBox
      hint={data.found.length > 0 ? "Falta alguma? " : ""}
      busy={busy}
      onLeaveOut={onLeaveOut}
    />
  );
  if (data.found.length === 0)
    return (
      <details className="bg-surface rounded-2xl px-5 py-3 text-sm sm:px-6">
        <summary className="focus-visible:outline-brand min-h-11 cursor-pointer py-2.5 focus-visible:outline-2">
          <strong className="font-semibold">Caixinha</strong>
          <span className="text-muted">
            {" "}
            ·{" "}
            {data.month.count > 0
              ? `guardou ${brl(data.month.stored)} e tirou ${brl(data.month.taken)}, fora da renda e dos gastos`
              : "nada encontrado neste mês"}
          </span>
        </summary>
        {form}
      </details>
    );
  return (
    <section aria-labelledby="caixinhas" className={CARD}>
      <div>
        <h2 id="caixinhas" className={CARD_TITLE}>
          Achamos dinheiro de caixinha
        </h2>
        <p className={SUBTITLE}>
          Guardar e tirar depois não é gasto nem renda: é o mesmo dinheiro mudando de lugar.
        </p>
      </div>
      {data.found.length > 0 && (
        <form
          className="bg-mist flex flex-col gap-3 rounded-xl p-4"
          onSubmit={(event) => {
            event.preventDefault();
            onLeaveOut(chosen);
          }}
        >
          <fieldset className="flex flex-col">
            <legend className="sr-only">Textos do extrato</legend>
            {data.found.map((box) => (
              <label key={box.pattern} className="flex min-h-11 items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={!skipped.includes(box.pattern)}
                  onChange={(e) =>
                    setSkipped(
                      e.target.checked
                        ? skipped.filter((p) => p !== box.pattern)
                        : [...skipped, box.pattern],
                    )
                  }
                  className="accent-brand size-4 shrink-0"
                />
                <span className="min-w-0 flex-1 break-words">
                  “{box.pattern}” ({count(box.count, "lançamento")}):{" "}
                  {[
                    box.stored !== "0.00" && `guardou ${brl(box.stored)}`,
                    box.taken !== "0.00" && `tirou ${brl(box.taken)}`,
                  ]
                    .filter(Boolean)
                    .join(" e ")}
                </span>
              </label>
            ))}
          </fieldset>
          <p className="text-muted text-xs">
            Vale para todos os meses, para os próximos extratos e também para os que você já tinha
            categorizado. O rendimento vem junto na retirada e fica de fora também.
          </p>
          <button
            type="submit"
            disabled={busy || chosen.length === 0}
            className={`${BTN_PRIMARY} self-start`}
          >
            Não contar como renda nem gasto
          </button>
        </form>
      )}
      {form}
    </section>
  );
}

/** O texto que o app não reconheceu: a pessoa escreve um pedaço dele. */
function WriteBox({
  hint,
  busy,
  onLeaveOut,
}: {
  hint: string;
  busy: boolean;
  onLeaveOut: (patterns: string[]) => void;
}) {
  const key = useId();
  const [text, setText] = useState("");
  return (
    <form
      className="flex flex-wrap items-end gap-3 pt-2"
      onSubmit={(event) => {
        event.preventDefault();
        onLeaveOut([text.trim()]);
      }}
    >
      <div className="min-w-0 flex-1 basis-56">
        <label htmlFor={key} className={LABEL}>
          {hint}Escreva um pedaço do texto que só aparece na caixinha
        </label>
        <input
          id={key}
          value={text}
          minLength={3}
          maxLength={60}
          onChange={(e) => setText(e.target.value)}
          className={FIELD}
        />
      </div>
      <button type="submit" disabled={busy || text.trim().length < 3} className={BTN_SECONDARY}>
        Não contar
      </button>
      <p className="text-muted basis-full text-xs">
        Tudo que tiver esse texto sai da renda e dos gastos. Para desfazer, apague a regra em
        Configurar → Regras. O saldo guardado só aparece no patrimônio se a caixinha estiver em
        Renda fixa.
      </p>
    </form>
  );
}

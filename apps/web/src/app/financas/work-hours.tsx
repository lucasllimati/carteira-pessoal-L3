"use client";

import { useId, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_SECONDARY, FIELD_BASE, ROW_QUIET } from "@/components/ui";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { MAX_WORK_HOURS, parseWorkHours, saveWorkHours, workHours } from "@/lib/work-hours";
import { divideMoney } from "@/lib/decimal";

/** A preferência de quem está na conta, guardada só neste navegador. */
export function useWorkHours(): [number | null, (hours: number | null) => void] {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : null;
  const [hours, setHours] = useState(() => (email === null ? null : workHours(email)));
  return [
    hours,
    (next) => {
      if (email !== null) saveWorkHours(email, next);
      setHours(next);
    },
  ];
}

/** Liga, muda e desliga "em horas de trabalho" nos gastos do mês (ideia B8). */
export function WorkHoursOption({
  hours,
  income,
  months,
  hidden,
  onChange,
}: {
  hours: number | null;
  /** Receita média por mês, em reais, e de quantos meses fechados ela saiu. */
  income: string;
  months: number;
  hidden: boolean;
  onChange: (hours: number | null) => void;
}) {
  const id = useId();
  const [text, setText] = useState(() => (hours === null ? "" : String(hours)));
  const [error, setError] = useState(false);
  return (
    <details className="text-sm">
      <summary className="text-brand cursor-pointer font-medium">
        {hours === null ? "Ver em horas de trabalho" : "Mudar as horas de trabalho"}
      </summary>
      <form
        noValidate
        className="mt-3 flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const next = parseWorkHours(text);
          setError(next === null);
          if (next !== null) onChange(next);
        }}
      >
        <p id={`${id}-hint`} className="text-muted max-w-prose text-xs">
          Mostra quanto tempo de trabalho paga cada gasto, pela sua receita média
          {` de ${formatMoney(income, "BRL", hidden)} por mês (${count(months, "mês fechado", "meses fechados")})`}
          . Trabalhar 8 horas por dia, 5 dias por semana, dá cerca de 173 horas por mês. As horas
          ficam só neste navegador.
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 font-medium">
            Horas que você trabalha por mês
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={MAX_WORK_HOURS}
              value={text}
              aria-describedby={`${id}-hint`}
              aria-invalid={error || undefined}
              onChange={(event) => setText(event.target.value)}
              className={`${FIELD_BASE} w-32`}
            />
          </label>
          <button type="submit" className={BTN_SECONDARY}>
            {hours === null ? "Mostrar" : "Salvar"}
          </button>
          {hours !== null && (
            <button
              type="button"
              className={ROW_QUIET}
              onClick={() => {
                setText("");
                setError(false);
                onChange(null);
              }}
            >
              Parar de mostrar
            </button>
          )}
        </div>
        <p role="alert" className="text-loss empty:hidden">
          {error ? `Informe de 1 a ${MAX_WORK_HOURS} horas, sem casas decimais.` : ""}
        </p>
        {hours !== null && (
          <p className="text-muted text-xs">
            Uma hora do seu trabalho vale {formatMoney(divideMoney(income, hours), "BRL", hidden)}.
          </p>
        )}
      </form>
    </details>
  );
}

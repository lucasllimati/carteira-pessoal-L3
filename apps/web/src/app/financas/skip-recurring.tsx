import { useId } from "react";

import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney } from "@/lib/format";
import { count, pick } from "@/lib/plural";

/**
 * A caixa "Deixar de fora" das importações: as linhas do extrato que parecem um lançamento
 * já criado por um recorrente ficam de fora (marcada, o padrão) ou entram mesmo assim.
 * Só aparece quando a prévia achou alguma; desmarcada, avisa que a linha entra em dobro.
 */
export function SkipRecurringOption({
  matched,
  checked,
  onChange,
}: {
  matched: number;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const noteId = useId();
  if (matched === 0) return null;
  return (
    <div className="flex flex-col gap-1">
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          aria-describedby={checked ? undefined : noteId}
          className="mt-1"
        />
        <span>
          Deixar de fora {count(matched, "linha que parece", "linhas que parecem")} já{" "}
          {pick(matched, "lançada", "lançadas")} por {pick(matched, "um recorrente", "recorrentes")}
        </span>
      </label>
      {!checked && (
        <p id={noteId} className="text-muted pl-6 text-sm">
          Importar mesmo assim: o lançamento do recorrente continua como está e{" "}
          {pick(matched, "a linha entra", "as linhas entram")} em dobro.
        </p>
      )}
    </div>
  );
}

/** Qual lançamento do recorrente a linha do extrato parece ser (o valor pode diferir até 10%). */
export function RecurringNote({
  match,
  currency,
  hidden,
}: {
  match: { description: string; posted_on: string; amount: string };
  currency: CurrencyCode;
  hidden: boolean;
}) {
  return (
    <span className="text-muted block text-xs">
      Parece o recorrente «{match.description}»: {formatMoney(match.amount, currency, hidden)},
      lançado em {formatDate(match.posted_on)}
    </span>
  );
}

import { count, pick } from "@/lib/plural";

/**
 * A caixa "Deixar de fora" das importações: as linhas do extrato que parecem um lançamento
 * já criado por um recorrente ficam de fora (marcada, o padrão) ou entram mesmo assim.
 * Só aparece quando a prévia achou alguma.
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
  if (matched === 0) return null;
  return (
    <label className="flex items-start gap-2 text-sm">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-1"
      />
      <span>
        Deixar de fora {count(matched, "linha que parece", "linhas que parecem")} já{" "}
        {pick(matched, "lançada", "lançadas")} por {pick(matched, "um recorrente", "recorrentes")}
        <span className="text-muted block">
          Desmarque para importar mesmo assim: o lançamento do recorrente continua como está e a
          linha entra em dobro.
        </span>
      </span>
    </label>
  );
}

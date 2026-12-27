import { CARD_TITLE } from "@/components/ui";
import type { BankPreview } from "@/lib/api";
import { previewText } from "@/lib/banks";
import { formatDate, formatMoney } from "@/lib/format";

/** O que ligar o banco vai trazer, antes de gravar: quantos entram, o saldo e os lançamentos. */
export function LinkPreview({ items, hidden }: { items: BankPreview[]; hidden: boolean }) {
  const money = (item: BankPreview, value: string) => formatMoney(value, item.currency, hidden);
  return (
    <section aria-labelledby="previa-banco" className="bg-mist flex flex-col gap-4 rounded-xl p-4">
      <div>
        <h3 id="previa-banco" tabIndex={-1} className={CARD_TITLE}>
          O que vai entrar
        </h3>
        <p className="text-muted text-sm">Nada foi gravado ainda. Confira e ligue.</p>
      </div>
      <ul role="status" className="flex flex-col gap-4">
        {items.map((item) => (
          <li key={item.external_id} className="flex flex-col gap-1 text-sm">
            <p className="font-semibold">
              {item.name}
              {item.new_account && <span className="text-muted font-normal"> · conta nova</span>}
            </p>
            <p>{previewText(item)}</p>
            <p className="tabular-nums">
              Saldo no app depois de ligar: {money(item, item.balance)}
              {item.bank_balance !== null &&
                (item.bank_balance === item.balance
                  ? ", igual ao do banco."
                  : `. No banco: ${money(item, item.bank_balance)}. A diferença aparece em Saldo para você conferir.`)}
            </p>
            {item.lines.length > 0 && (
              <details>
                <summary className="text-brand focus-visible:outline-brand min-h-11 cursor-pointer content-center rounded-sm font-semibold focus-visible:outline-2 sm:min-h-8">
                  Ver os lançamentos
                </summary>
                <ul className="divide-line max-h-80 divide-y overflow-y-auto">
                  {item.lines.map((line, index) => (
                    <li key={index} className="flex justify-between gap-4 py-2">
                      <span className="min-w-0 break-words">
                        <span className="text-muted">{formatDate(line.posted_on)}</span>{" "}
                        {line.description}
                      </span>
                      <span className="shrink-0 tabular-nums">{money(item, line.amount)}</span>
                    </li>
                  ))}
                </ul>
                {item.inserted > item.lines.length && (
                  <p className="text-muted">Mostrando os {item.lines.length} mais novos.</p>
                )}
              </details>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

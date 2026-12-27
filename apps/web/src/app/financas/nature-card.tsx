import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { FinanceInsights } from "@/lib/api";
import { progressPercent } from "@/lib/decimal";
import { NATURES } from "@/lib/finance";
import { formatMoney } from "@/lib/format";
import { needSplit, shareOf } from "@/lib/insights-month";

const NAMES = new Map<string, string>(NATURES.map((n) => [n.value, n.label]));

/** Quanto do mês é essencial e quanto é escolha, pela natureza de cada categoria. */
export function NatureCard({
  natures: all,
  hidden,
  onSetUp,
}: {
  natures: FinanceInsights["natures"];
  hidden: boolean;
  onSetUp: () => void;
}) {
  // O que foi pago por outra pessoa não é escolha nem necessidade de quem pagou.
  const natures = all.filter((n) => n.nature !== "owed");
  const known = natures.filter((n) => n.nature !== null);
  if (known.length === 0) return null;
  const split = needSplit(natures);
  const share = (part: string) => (hidden ? "•••" : `${shareOf(part, split.total)}%`);
  // Com a maior parte sem dizer, "15% é essencial" enganaria.
  const unclear = Number(shareOf(split.unknown, split.total)) > 50;
  const title = hidden
    ? "Essencial e escolha"
    : unclear
      ? `Falta dizer para que serve ${share(split.unknown)} do gasto`
      : `${share(split.needed)} do gasto é essencial, ${share(split.chosen)} é escolha`;
  return (
    <section aria-labelledby="natureza" className={CARD}>
      <div>
        <h2 id="natureza" className={CARD_TITLE}>
          {title}
        </h2>
        <p className={SUBTITLE}>
          Essencial é o que não dá para cortar de um mês para o outro, com impostos e tarifas.
        </p>
      </div>
      <ul className="flex flex-col gap-2.5">
        {natures.map((row) => (
          <li key={row.nature ?? "none"} className="flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0">
                {NAMES.get(row.nature ?? "") ?? "Sem dizer para que serve"}
              </span>
              <span className="shrink-0 tabular-nums">
                {formatMoney(row.total, "BRL", hidden)}
                {!hidden && <span className="text-muted"> · {share(row.total)}</span>}
              </span>
            </div>
            <div className="bg-mist h-2 overflow-hidden rounded-full" aria-hidden="true">
              <div
                className="h-full rounded-full"
                style={{
                  width: `${hidden ? 0 : progressPercent(row.total, split.total)}%`,
                  background: row.nature === null ? "var(--cat-other)" : "var(--series-1)",
                }}
              />
            </div>
          </li>
        ))}
      </ul>
      <button type="button" onClick={onSetUp} className={`${BTN_LINK} self-start`}>
        Mudar para que serve cada categoria
      </button>
    </section>
  );
}

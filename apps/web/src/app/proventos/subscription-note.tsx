import { formatShare } from "@/lib/format";
import { originLabel, type OriginSummary } from "@/lib/income-origin";

/**
 * Quanto do período veio do rendimento normal e quanto veio de subscrição (recibos e
 * direitos, que contam junto com o fundo, ADR 0029). As cores são as do gráfico "Normal ×
 * subscrição", para ligar o número à barra.
 */
export function SubscriptionNote({
  summary,
  money,
  hidden,
  separated,
  onSeparate,
}: {
  summary: OriginSummary;
  money: (value: string) => string;
  hidden: boolean;
  /** O gráfico já está dividido assim (ou por código). */
  separated: boolean;
  onSeparate: () => void;
}) {
  const rows = [
    { key: "main", swatch: "bg-[var(--cat-1)]", ...summary.normal, note: null },
    {
      key: "subscription",
      swatch: "bg-[var(--cat-4)]",
      ...summary.subscription,
      note: summary.codes.join(", "),
    },
  ];
  return (
    <div
      role="group"
      aria-label="Rendimento normal e de subscrição no período"
      className="bg-mist flex flex-col gap-3 rounded-xl p-4"
    >
      <p className="text-sm">
        Parte do rendimento veio de subscrição. Ela já está somada ao fundo nos totais; aqui você vê
        cada parte.
      </p>
      <dl className="grid gap-3 sm:grid-cols-2">
        {rows.map((row) => (
          <div key={row.key} className="flex flex-col gap-1">
            <dt className="text-muted flex items-center gap-2 text-sm">
              <span aria-hidden="true" className={`${row.swatch} size-3 rounded-sm`} />
              {originLabel(row.key)}
              {row.note ? ` (${row.note})` : ""}
            </dt>
            <dd className="font-display text-xl font-semibold tabular-nums">
              {money(row.total)}{" "}
              <span className="text-muted text-sm font-normal">
                · {formatShare(row.share, hidden)}
              </span>
            </dd>
          </div>
        ))}
      </dl>
      {!separated && (
        <button
          type="button"
          onClick={onSeparate}
          className="text-brand self-start text-sm font-medium underline underline-offset-2"
        >
          Separar no gráfico
        </button>
      )}
    </div>
  );
}

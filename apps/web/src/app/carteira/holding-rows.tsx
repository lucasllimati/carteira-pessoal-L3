import Link from "next/link";

import { SignedPercent } from "@/components/finance";
import { BTN_LINK } from "@/components/ui";
import type { Holding } from "@/lib/api";
import { COLUMN_LABEL, investedIn, weightLabel } from "@/lib/class-boxes";
import { percentOf } from "@/lib/decimal";
import { formatMoney, formatShare } from "@/lib/format";

import { Dash } from "./shared";

/** Renda fixa, fundos e conta da classe: uma linha por investimento, sem cotação da bolsa. */
export function HoldingRows({
  holdings,
  netWorth,
  hidden,
}: {
  holdings: Holding[];
  netWorth: string | null;
  hidden: boolean;
}) {
  return (
    <div className="border-line border-t px-4 pb-4">
      <ul className="divide-line divide-y">
        {holdings.map((h) => {
          const weight = netWorth === null ? null : percentOf(h.current_value, netWorth, 2);
          return (
            <li
              key={h.id}
              className="grid grid-cols-2 items-start gap-x-4 gap-y-2 py-3 text-sm md:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))]"
            >
              <div className="col-span-2 min-w-0 md:col-span-1">
                <p className="font-semibold break-words">{h.name}</p>
                <p className="text-muted text-xs">
                  {[h.institution, h.rate_label].filter(Boolean).join(" · ") ||
                    "sem instituição informada"}
                </p>
              </div>
              <Figure label={COLUMN_LABEL.value}>
                {formatMoney(h.current_value, h.currency, hidden)}
              </Figure>
              <Figure label={COLUMN_LABEL.cost}>
                {formatMoney(investedIn(h), h.currency, hidden)}
              </Figure>
              <Figure label="Rendimento">
                {h.incomplete || h.yield_pct === null ? (
                  <Dash />
                ) : (
                  <SignedPercent value={h.yield_pct} hidden={hidden} />
                )}
              </Figure>
              <Figure label={weightLabel(h.currency)}>
                {weight === null ? <Dash /> : formatShare(weight, hidden)}
              </Figure>
            </li>
          );
        })}
      </ul>
      <Link href="/renda-fixa" className={BTN_LINK}>
        Ver tudo em Renda fixa
      </Link>
    </div>
  );
}

function Figure({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="tabular-nums md:text-right">
      <p className="text-muted text-xs">{label}</p>
      <p>{children}</p>
    </div>
  );
}

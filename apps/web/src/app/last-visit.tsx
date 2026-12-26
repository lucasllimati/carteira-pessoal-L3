"use client";

import { useEffect, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { todayIso } from "@/lib/forms";
import { formatDate } from "@/lib/format";
import { LAST_VISIT, nextVisit, sinceLastVisit } from "@/lib/last-visit";
import { readOwn, writeOwn } from "@/lib/person-store";

/** "Desde a última visita": o que caiu e fechou enquanto a pessoa não olhava. Sem nada, some. */
export function LastVisit({
  sources,
  hidden,
}: {
  sources: Parameters<typeof sinceLastVisit>[0];
  hidden: boolean;
}) {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const today = todayIso();
  const [visit] = useState(() => nextVisit(readOwn(LAST_VISIT, email), today));
  useEffect(() => writeOwn(LAST_VISIT, email, visit.save), [email, visit.save]);
  if (visit.since === null) return null;
  const lines = sinceLastVisit(sources, visit.since, today, hidden);
  if (lines.length === 0) return null;
  return (
    <div className="bg-mist rounded-xl p-3 text-sm">
      <p className="font-medium">Desde a sua visita de {formatDate(visit.since)}</p>
      <ul className="mt-1 flex flex-col gap-1">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </div>
  );
}

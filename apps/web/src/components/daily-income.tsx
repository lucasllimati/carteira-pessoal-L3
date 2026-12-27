"use client";

import { useEffect, useRef, useState } from "react";

import { changedIncome, dailyIncome } from "@/lib/daily-income";
import { syncMessage } from "@/lib/income-auto";

import { usePortfolio } from "./portfolio-provider";

/**
 * Busca do dia dos proventos na B3, sem clique e só com as cotações ligadas. Só fala quando
 * algo mudou; uma falha fica calada, porque o botão de Proventos mostra o motivo.
 */
export function DailyIncome({ onChanged }: { onChanged: () => Promise<unknown> }) {
  const { quotes, offline, session, activePortfolioId } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : null;
  const changed = useRef(onChanged);
  const [message, setMessage] = useState<{ portfolio: string | null; text: string } | null>(null);
  useEffect(() => {
    changed.current = onChanged;
  });
  useEffect(() => {
    if (!quotes || offline || email === null) return;
    dailyIncome(email)?.then(
      (result) => {
        if (!changedIncome(result)) return;
        setMessage({ portfolio: activePortfolioId, text: syncMessage(result) });
        void changed.current();
      },
      () => undefined,
    );
  }, [quotes, offline, email, activePortfolioId]);
  return (
    <p role="status" className="bg-mist rounded-xl p-3 text-sm empty:hidden">
      {message && message.portfolio === activePortfolioId
        ? `Proventos da B3, busca de hoje: ${message.text}`
        : ""}
    </p>
  );
}

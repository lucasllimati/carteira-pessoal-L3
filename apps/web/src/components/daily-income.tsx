"use client";

import { useEffect, useRef, useState } from "react";

import { changedIncome, dailyIncome } from "@/lib/daily-income";
import { todayIso } from "@/lib/forms";
import { syncMessage } from "@/lib/income-auto";
import { dailyHistory } from "@/lib/income-auto-history";
import { historyMessage } from "@/lib/income-check";
import { count } from "@/lib/plural";

import { usePortfolio } from "./portfolio-provider";

/**
 * Busca do dia dos proventos, sem clique e só com as cotações ligadas: a B3 e, se a pessoa
 * ligou "Buscar sozinho", o histórico do Yahoo dos meses recentes. Só fala quando algo mudou ou
 * quando a B3 não respondeu: sem ela, o que já foi anunciado não aparece na tela.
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
    const say = (text: string, reload = true) => {
      setMessage((old) => ({
        portfolio: activePortfolioId,
        text: old?.portfolio === activePortfolioId ? `${old.text} ${text}` : text,
      }));
      if (reload) void changed.current();
    };
    const run = async () => {
      // A B3 primeiro: o anúncio dela é mais exato e toma o lugar do estimado do Yahoo.
      const b3 = await dailyIncome(email)?.catch(() => null);
      if (b3 && changedIncome(b3)) say(`B3: ${syncMessage(b3)}`);
      else if (b3 && b3.failed.length > 0) {
        say(
          `A B3 não respondeu agora para ${count(b3.failed.length, "ativo")}: um provento já anunciado pode não estar aqui. O app tenta de novo sozinho.`,
          false,
        );
      }
      const yahoo = await dailyHistory(email, todayIso())?.catch(() => null);
      if (yahoo && yahoo.created + yahoo.removed > 0) say(`Yahoo: ${historyMessage(yahoo)}`);
    };
    void run();
  }, [quotes, offline, email, activePortfolioId]);
  return (
    <p role="status" className="bg-mist rounded-xl p-3 text-sm empty:hidden">
      {message && message.portfolio === activePortfolioId
        ? `Proventos, busca de hoje. ${message.text}`
        : ""}
    </p>
  );
}

"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import { currentMonth } from "@/lib/finance";

import { usePortfolio } from "./portfolio-provider";

/**
 * Selo do item "Finanças" no menu: quantas categorias estouraram o orçamento neste mês
 * (Finanças F3b). Lê ao abrir o app e quando Finanças muda (`FINANCE_CHANGED_EVENT`); se a
 * leitura falhar, fica sem selo. Com os valores ocultos, some (contaria a situação, que a
 * aba Orçamento também esconde). Sem nenhuma estourada, mostra o `fallback`.
 */
export function BudgetMenuBadge({ fallback = null }: { fallback?: React.ReactNode }) {
  const { hidden } = usePortfolio();
  const [over, setOver] = useState(0);
  const latest = useRef(0);

  const load = useCallback(async () => {
    const request = ++latest.current;
    try {
      const budget = await api.getMonthBudget(currentMonth());
      if (request === latest.current) {
        setOver(budget.lines.filter((line) => line.status === "over").length);
      }
    } catch {
      // Sem Finanças, sem chave ou servidor ocupado: sem selo.
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- busca ao montar; o estado só muda depois da resposta da API
    void load();
    const onChange = () => void load();
    window.addEventListener(api.FINANCE_CHANGED_EVENT, onChange);
    return () => window.removeEventListener(api.FINANCE_CHANGED_EVENT, onChange);
  }, [load]);

  if (hidden || over === 0) return fallback;
  return (
    <span className="bg-loss/15 text-loss grid min-w-[1.125rem] place-items-center rounded-full px-1 text-xs font-semibold">
      <span aria-hidden="true">{over}!</span>
      <span className="sr-only">
        {over === 1
          ? "1 categoria estourou o orçamento neste mês"
          : `${over} categorias estouraram o orçamento neste mês`}
      </span>
    </span>
  );
}
